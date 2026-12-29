"""密钥生命周期与请求隔离测试。配置、凭据和 HTTP 响应全部由测试提供。"""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx
from langsmith import tracing_context

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from skillrebuild import credentials, model_config as cfg
from skillrebuild.quiz_model import Classroom, ModelError


class ModelKeyTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "models.local.json"
        self.enterContext(patch.object(cfg, "CONFIG_PATH", self.path))
        self.enterContext(tracing_context(enabled=False))
        self.vault = {}
        self.store = self.enterContext(patch.object(credentials, "store", side_effect=self._store))
        self.load = self.enterContext(patch.object(credentials, "load", side_effect=self._load))
        self.remove = self.enterContext(patch.object(credentials, "remove", side_effect=self._remove))
        self.requests = []
        self.transport = httpx.MockTransport(self._respond)
        self.config = {
            "models": {"main": {"base_url": "https://one.invalid/v1", "model": "fake", "key_env": ""}},
            "agents": dict.fromkeys(cfg.ROLES, "main"),
        }
        cfg.save_config(self.config)

    def _store(self, profile, token):
        self.vault[credentials.target(profile)] = token

    def _load(self, profile):
        try:
            return self.vault[credentials.target(profile)]
        except KeyError:
            raise ValueError("测试凭据不存在") from None

    def _remove(self, profile):
        self.vault.pop(credentials.target(profile), None)

    def _respond(self, request):
        self.requests.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "[2]"}}]})

    def _client(self, config, secrets=None):
        client = Classroom(config, secrets, transport=self.transport)
        self.addCleanup(client.close)
        return client

    def _save(self, edits):
        source = cfg.read_config()
        return cfg.save_editor(deepcopy(source), edits, source)

    def test_save_keep_replace_and_clear(self):
        saved = self._save({"main": "fake-first-token"})
        first = saved["models"]["main"]
        self.assertEqual(self.vault, {credentials.target(first): "fake-first-token"})
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), saved)
        self.assertNotIn("fake-first-token", self.path.read_text(encoding="utf-8"))
        self.assertEqual(self._save({}), saved)
        self.store.assert_called_once()
        self.remove.assert_not_called()

        replacement = self._save({"main": "fake-second-token"})["models"]["main"]
        self.assertNotEqual(first["key_id"], replacement["key_id"])
        self.assertEqual(self.vault, {credentials.target(replacement): "fake-second-token"})
        self.remove.assert_called_once_with(first)
        self.assertNotIn("fake-second-token", self.path.read_text(encoding="utf-8"))
        self.assertEqual(self._save({"main": None}), self.config)
        self.assertEqual(self.vault, {})
        self.assertEqual(cfg.read_config(), self.config)

    def test_deleting_profile_cleans_only_its_credential(self):
        self.config["models"]["other"] = self.config["models"]["main"].copy()
        cfg.save_config(self.config)
        saved = self._save({"main": "fake-kept-token", "other": "fake-removed-token"})
        edited = deepcopy(saved)
        removed = edited["models"].pop("other")
        cfg.save_editor(edited, {}, saved)
        self.remove.assert_called_once_with(removed)
        self.assertEqual(cfg.read_config(), edited)
        self.assertEqual(self.vault, {credentials.target(edited["models"]["main"]): "fake-kept-token"})

    def test_cleanup_warning_does_not_undo_successful_save_or_reveal_tokens(self):
        saved = self._save({"main": "fake-old-token"})
        warnings = []
        self.remove.side_effect = ValueError("模拟系统拒绝清除")
        updated = cfg.save_editor(deepcopy(saved), {"main": "fake-new-token"}, saved, warnings.append)
        self.assertEqual(cfg.read_config(), updated)
        self.assertEqual(credentials.load(updated["models"]["main"]), "fake-new-token")
        self.assertEqual(len(warnings), 1)
        self.assertIn(credentials.target(saved["models"]["main"]), warnings[0])
        self.assertNotIn("-token", warnings[0])

    def test_malformed_token_never_reaches_storage_or_request(self):
        for token in ("   ", "fake token", "fake\ntoken", "非英文"):
            with self.subTest(token=token):
                with self.assertRaises(ValueError):
                    self._save({"main": token})
                with self.assertRaises(ModelError):
                    self._client(self.config, {"@main": token})
        self.assertEqual(cfg.read_config(), self.config)
        self.store.assert_not_called()
        self.assertEqual(self.requests, [])

    def test_failed_file_replace_preserves_previous_key_and_config(self):
        saved = self._save({"main": "fake-prior-token"})
        before = self.path.read_bytes(), self.vault.copy()
        with patch.object(cfg.os, "replace", side_effect=PermissionError("模拟文件占用")):
            with self.assertRaises(PermissionError):
                self._save({"main": "fake-pending-token"})
        self.assertEqual((self.path.read_bytes(), self.vault), before)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertEqual(cfg.read_config(), saved)
        self.assertEqual(credentials.load(saved["models"]["main"]), "fake-prior-token")

    def test_rollback_continues_if_one_cleanup_fails(self):
        edited = deepcopy(self.config)
        edited["models"]["other"] = edited["models"]["main"].copy()
        warnings = []

        def fail_first(profile):
            if self.remove.call_count == 1:
                raise ValueError("无法清理第一项")
            self._remove(profile)

        self.remove.side_effect = fail_first
        with patch.object(cfg.os, "replace", side_effect=PermissionError("配置不可写")):
            with self.assertRaisesRegex(PermissionError, "配置不可写"):
                cfg.save_editor(edited, {"main": "first-token", "other": "second-token"},
                                self.config, warnings.append)
        self.assertEqual(self.remove.call_count, 2)
        self.assertEqual(cfg.read_config(), self.config)
        self.assertEqual(list(self.vault.values()), ["first-token"])
        self.assertEqual(len(warnings), 1)
        self.assertNotIn("first-token", warnings[0])

    def test_partial_store_failure_removes_only_pending_credentials(self):
        saved = self._save({"main": "fake-prior-token"})
        edited = deepcopy(saved)
        edited["models"]["other"] = self.config["models"]["main"].copy()
        before = self.path.read_bytes(), self.vault.copy()

        def fail_second(profile, token):
            if token == "fake-failing-token":
                raise ValueError("模拟第二条凭据写入失败")
            self._store(profile, token)

        self.store.side_effect = fail_second
        with self.assertRaisesRegex(ValueError, "第二条"):
            cfg.save_editor(edited, {"main": "fake-pending-token", "other": "fake-failing-token"}, saved)
        self.assertEqual((self.path.read_bytes(), self.vault), before)
        self.remove.assert_called_once()

    def test_stale_editor_does_not_overwrite_newer_credentials(self):
        current = self._save({"main": "fake-current-token"})
        with self.assertRaises(ValueError):
            cfg.save_editor(self.config, {"main": "fake-stale-token"}, self.config)
        self.assertEqual(cfg.read_config(), current)
        self.store.assert_called_once()
        self.remove.assert_not_called()

    def test_saved_tokens_are_assigned_by_profile_even_at_same_endpoint(self):
        other = self.config["models"]["main"].copy()
        self.config["models"]["other"] = other
        self.config["agents"].update(plain="other", review="other")
        cfg.save_config(self.config)
        self._save({"main": "fake-main-token", "other": "fake-other-token"})
        client = self._client(cfg.read_config())
        for role in ("original", "plain", "basic", "review"):
            self.assertEqual(client.check(role).ids, [2])
            request = self.requests[-1]
            name = self.config["agents"][role]
            self.assertEqual(request.headers["Authorization"], f"Bearer fake-{name}-token")
            self.assertEqual(str(request.url), "https://one.invalid/v1/chat/completions")
            self.assertNotIn(b"-token", request.content)
        self.assertEqual(self.load.call_count, 2)
        self.assertEqual(len(self.requests), 4)
        self.assertNotIn("-token", self.path.read_text(encoding="utf-8"))

    def test_remote_override_is_temporary_and_local_is_anonymous(self):
        self.config["models"]["local"] = {"base_url": "http://127.0.0.1:11434/v1", "model": "fake", "key_env": ""}
        self.config["agents"]["plain"] = "local"
        cfg.save_config(self.config)
        before = self.path.read_bytes()
        with self.assertRaises(ModelError):
            self._client(self.config)
        self.assertEqual(self.requests, [])
        client = self._client(self.config, {"@main": "fake-temporary-token"})
        client.check("original")
        client.check("plain")
        self.assertEqual(self.requests[0].headers["Authorization"], "Bearer fake-temporary-token")
        self.assertEqual(self.requests[1].url.host, "127.0.0.1")
        self.assertNotIn("Authorization", self.requests[1].headers)
        self.assertEqual(self.path.read_bytes(), before)
        self.store.assert_not_called()
        self.load.assert_not_called()
        with self.assertRaises(ModelError):
            self._client(cfg.read_config())

    def test_changed_endpoint_cannot_reuse_previous_token(self):
        saved = self._save({"main": "fake-original-token"})
        changed = deepcopy(saved)
        changed["models"]["main"]["base_url"] = "https://two.invalid/v1"
        with self.assertRaises(ValueError):
            cfg.save_editor(changed, {}, saved)
        self.assertEqual(cfg.read_config(), saved)
        # 手工改 JSON 后即使保留旧引用，凭据目标名仍须匹配接口地址。
        with self.assertRaises(ModelError):
            self._client(changed)
        self.assertEqual(self.requests, [])
        cfg.save_editor(changed, {"main": "fake-replacement-token"}, saved)
        client = self._client(cfg.read_config())
        client.check("original")
        self.assertEqual(self.requests[0].url.host, "two.invalid")
        self.assertEqual(self.requests[0].headers["Authorization"], "Bearer fake-replacement-token")
        self.assertEqual(list(self.vault.values()), ["fake-replacement-token"])


if __name__ == "__main__":
    unittest.main()
