"""SkillRebuild Studio Web API 离线集成测试（临时目录隔离，不改动项目归档）。"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from skillrebuild import ocean_archive
from skillrebuild.classroom_bank import SKILLS
from skillrebuild.web_server import create_server


class WebServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.dist = self.root / "dist"
        self.dist.mkdir()
        (self.dist / "index.html").write_text("<!doctype html><title>Test</title>", encoding="utf-8")
        self.server = create_server(self.root, dist_dir=self.dist, port=0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.run_manager.close_all()
        self.server.server_close()
        self.tmp.cleanup()

    def _req(self, path: str, payload: dict | None = None):
        url = f"http://127.0.0.1:{self.port}{path}"
        if payload is None:
            with urlopen(url) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        data = json.dumps(payload).encode("utf-8")
        req = Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_bootstrap_and_heldout_isolation(self):
        status, health = self._req("/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(health["ok"])

        status, boot = self._req("/api/bootstrap")
        self.assertEqual(status, 200)
        self.assertEqual(len(boot["skills"]), 3)
        self.assertEqual(len(boot["stages"]), 5)
        self.assertEqual(len(boot["table4"]["tasks"]), 5)
        raw = json.dumps(boot, ensure_ascii=False)
        for heldout_flag in SKILLS["flag"]["test"]:
            self.assertNotIn(f'"{heldout_flag}"', raw)

    def test_live_step_fast_forward_archive_and_verify(self):
        _, started = self._req("/api/runs/start", {"skills": ["tide"], "budget": 6, "seed": 42, "trials": 1})
        run_id = started["run_id"]
        self.assertEqual(len(started["meta"]), 1)

        _, step1 = self._req(f"/api/runs/{run_id}/step", {"count": 1})
        self.assertFalse(step1["done"])
        self.assertEqual(len(step1["events"]), 1)
        self.assertEqual(ocean_archive.list_batches(self.root), [])

        _, done = self._req(f"/api/runs/{run_id}/step", {"fast_forward": True})
        self.assertTrue(done["done"])
        self.assertTrue(done["saved"])
        batch_id = done["batch"]["id"]

        _, loaded = self._req(f"/api/batches/{batch_id}")
        self.assertEqual(loaded["batch"]["id"], batch_id)

        _, verified = self._req(f"/api/batches/{batch_id}/verify", {})
        self.assertTrue(verified["ok"])
        self.assertGreaterEqual(verified["checked_files"], 7)

        with urlopen(f"http://127.0.0.1:{self.port}/api/batches/{batch_id}/report") as resp:
            html = resp.read().decode("utf-8")
            self.assertIn("Daydreaming 方法复现记录", html)

    def test_cancel_leaves_no_archive(self):
        _, started = self._req("/api/runs/start", {"skills": ["buoy"], "budget": 12, "seed": 42, "trials": 1})
        run_id = started["run_id"]
        self._req(f"/api/runs/{run_id}/step", {"count": 2})
        _, cancelled = self._req(f"/api/runs/{run_id}/cancel", {})
        self.assertTrue(cancelled["cancelled"])
        self.assertEqual(ocean_archive.list_batches(self.root), [])

    def test_assistant_commands_and_queries(self):
        _, cmd = self._req("/api/assistant", {"text": "跑浮标统计，预算 6，种子 43"})
        self.assertEqual(cmd["kind"], "run")
        self.assertEqual(cmd["launch_params"], {"skills": ["buoy"], "budget": 6, "seed": 43, "trials": 1})

        _, started = self._req("/api/runs/start", {"skills": ["tide"], "budget": 12, "seed": 42, "trials": 1})
        _, done = self._req(f"/api/runs/{started['run_id']}/step", {"fast_forward": True})
        bid = done["batch"]["id"]

        _, mistakes = self._req("/api/assistant", {"text": "这次错在哪？", "batch_id": bid})
        self.assertIn("29", mistakes["reply"])
        self.assertIn("72", mistakes["reply"])

        _, formula = self._req("/api/assistant", {"text": "恢复率怎么算？", "batch_id": bid})
        self.assertIn("87.5%", formula["reply"])

    def test_security_guards(self):
        with self.assertRaises(HTTPError) as ctx:
            self._req("/api/open-folder", {"target": "arbitrary"})
        self.assertEqual(ctx.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
