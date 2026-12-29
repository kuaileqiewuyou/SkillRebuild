"""离线验证推理包完整性、回环端口和子进程回收，不启动真实模型。"""

import hashlib
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from skillrebuild import study_local as local


class LocalTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.exe, self.weights = local._paths(self.root)

    def test_missing_package_and_template(self):
        self.assertFalse(local.available(self.root))
        with (
            patch.object(local.subprocess, "Popen") as proc,
            self.assertRaises(RuntimeError),
            local.local_profile(self.root),
        ):
            self.fail("没有可用的推理包")
        proc.assert_not_called()
        template = local.profile_template()
        self.assertEqual(template["key_env"], "")
        self.assertEqual(template["model"], local.MODEL)
        self.assertEqual(urlsplit(template["base_url"]).hostname, "127.0.0.1")

    def test_content_and_extra_library_checked_before_launch(self):
        self.exe.parent.mkdir(parents=True)
        self.exe.write_bytes(b"server")
        self.weights.write_bytes(b"weights")
        dll = self.exe.with_name("backend.dll")
        dll.write_bytes(b"library")
        self.enterContext(patch.object(local, "available", return_value=True))
        self.enterContext(patch.object(local, "_SERVER_SHA", local._digest(self.exe)))
        self.enterContext(patch.object(local, "_GGUF_SHA", local._digest(self.weights)))
        manifest = "".join(f"{p.name} {local._digest(p)}\n" for p in (dll, self.exe))
        self.enterContext(patch.object(local, "_BIN_SHA", hashlib.sha256(manifest.encode()).hexdigest()))
        self.assertEqual(local._verify(self.root), (self.exe, self.weights))
        with patch.object(local.subprocess, "Popen") as proc:
            for path in (dll, self.exe, self.weights, dll.with_name("new.dll")):
                original = path.read_bytes() if path.exists() else None
                path.write_bytes(b"modified")
                with self.assertRaises(RuntimeError), local.local_profile(self.root):
                    self.fail("不得启动校验未通过的程序")
                if original:
                    path.write_bytes(original)
            proc.assert_not_called()

    def test_device_selection(self):
        result = Mock(stdout=b"Available devices:\n  Vulkan0: AMD\n  Vulkan1: NVIDIA RTX\n")
        with patch.object(local.subprocess, "run", return_value=result):
            self.assertEqual(local._device(self.exe, {}), "Vulkan1")
            result.stdout = b"No devices"
            self.assertEqual(local._device(self.exe, {}), "none")

    def fake_launch(self):
        self.enterContext(patch.object(local, "_verify", return_value=(self.exe, self.weights)))
        self.enterContext(patch.object(local, "_device", return_value="Vulkan2"))
        proc = self.enterContext(patch.object(local.subprocess, "Popen"))
        proc.return_value.poll.return_value = None
        return proc

    def test_launch_is_local_and_uses_no_external_options(self):
        proc = self.fake_launch()
        with (
            patch.dict(os.environ, LLAMA_ARG_HOST="0.0.0.0", HF_TOKEN="example"),
            patch.object(local, "_wait_ready"),
            local.local_profile(self.root) as profile,
        ):
            args = proc.call_args.args[0]
            options = proc.call_args.kwargs
            self.assertEqual(options["cwd"], self.exe.parent)
            self.assertNotIn("LLAMA_ARG_HOST", options["env"])
            self.assertNotIn("HF_TOKEN", options["env"])
            self.assertIn("--no-webui", args)
            for flag, value in (
                ("--host", "127.0.0.1"),
                ("--device", "Vulkan2"),
                ("--parallel", "1"),
                ("--temp", "0"),
                ("--seed", "42"),
                ("-c", "8192"),
                ("--n-predict", "600"),
            ):
                self.assertEqual(args[args.index(flag) + 1], value)
            port = int(args[args.index("--port") + 1])
            self.assertGreater(port, 0)
            self.assertEqual(profile["base_url"], f"http://127.0.0.1:{port}/v1")
            proc.return_value.terminate.assert_not_called()
        proc.return_value.terminate.assert_called_once_with()
        proc.return_value.wait.assert_called_once()

    def test_cleanup_on_startup_and_consumer_errors(self):
        proc = self.fake_launch()
        for failure in (RuntimeError("startup"), None):
            with (
                patch.object(local, "_wait_ready", side_effect=failure),
                self.assertRaises(RuntimeError),
                local.local_profile(self.root),
            ):
                raise RuntimeError("consumer error")
        self.assertEqual(proc.return_value.terminate.call_count, 2)

    def test_wrong_model_is_not_accepted(self):
        child = Mock()
        child.poll.return_value = None
        with patch.object(local.httpx, "Client") as session:
            reply = session.return_value.__enter__.return_value.get.return_value
            reply.status_code = 200
            reply.json.return_value = {"data": [{"id": "wrong-model"}]}
            with self.assertRaises(RuntimeError):
                local._wait_ready(child, local.profile_template())
            self.assertFalse(session.call_args.kwargs["trust_env"])
            self.assertFalse(session.call_args.kwargs["follow_redirects"])

    def test_exit_and_timeout(self):
        child = Mock()
        child.poll.return_value = 0
        local._stop(child)
        child.terminate.assert_not_called()
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired("test", 5), 0]
        local._stop(child)
        child.kill.assert_called_once_with()
        self.assertEqual(child.wait.call_count, 2)
