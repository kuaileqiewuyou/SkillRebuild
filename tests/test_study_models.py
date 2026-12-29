"""全程使用合成配置、临时密钥和内存 HTTP 传输。"""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from skillrebuild import credentials
from skillrebuild.model_config import ROLES
from skillrebuild.study_models import (
    StudyModelError,
    StudyModels,
    estimate,
    flash_range,
)


def reply(content="答案", **extra):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}], **extra})


class StudyModelTests(unittest.TestCase):
    def setUp(self):
        self.profile = {"base_url": "http://127.0.0.1:7777/v1/", "model": "local-test", "key_env": ""}
        self.config = {"models": {"main": self.profile}, "agents": dict.fromkeys(ROLES, "main")}
        self.bindings = dict.fromkeys(("target", "builder", "evaluator"), "main")
        self.requests = []
        self.answers = []
        self.transport = httpx.MockTransport(self.handle)
        self.vault = self.enterContext(patch.object(credentials, "load", return_value="test-vault-secret"))

    def handle(self, request):
        self.requests.append(request)
        item = self.answers.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def client(self, secrets=None):
        client = StudyModels(self.config, self.bindings, secrets, self.transport)
        self.addCleanup(client.close)
        return client

    def test_isolation_and_lifetime(self):
        self.answers = [reply() for _ in range(4)]
        for response in self.answers:
            response.headers["Set-Cookie"] = "history=test; Path=/"
        roles = ["target", "builder", "evaluator", "target"]
        with self.client() as client:
            sessions = list(client._sessions.values())
            self.assertEqual(len(set(sessions)), 3)
            for i, role in enumerate(roles):
                result = client.complete(role, role, f"第 {i} 题")
                self.assertIsNone(result["total_tokens"])
                self.assertEqual(result["model"], "local-test")
                req = self.requests[-1]
                self.assertEqual(req.method, "POST")
                self.assertEqual(str(req.url), "http://127.0.0.1:7777/v1/chat/completions")
                self.assertNotIn("cookie", req.headers)
                self.assertNotIn("authorization", req.headers)
                self.assertEqual(
                    json.loads(req.content),
                    {
                        "model": "local-test",
                        "stream": False,
                        "messages": [
                            {"role": "system", "content": role},
                            {"role": "user", "content": f"第 {i} 题"},
                        ],
                    },
                )
        self.assertTrue(all(s.is_closed for s in sessions))
        self.assertFalse(client._keys)
        with self.assertRaises(StudyModelError):
            client.complete("target", "规则", "样例")
        self.assertEqual(len(self.requests), 4)

    def test_selected_profiles_and_credential_sources(self):
        self.profile.update(key_id="a" * 32)
        self.config["models"].update(
            {
                "other": {
                    "base_url": "https://other.invalid/v1",
                    "model": "second",
                    "key_env": "TEST_STUDY_SLOT",
                },
                "session": {"base_url": "https://session.invalid/v1", "model": "third", "key_env": ""},
                "unused": {**self.profile, "key_id": "b" * 32},
            }
        )
        self.bindings.update(builder="other", evaluator="session")
        self.answers = [reply(), reply(), reply()]
        with patch.dict(os.environ, TEST_STUDY_SLOT="test-env-secret"):
            client = self.client({"@session": "test-input-secret"})
        self.vault.assert_called_once_with(self.profile)
        # 用户在另一个窗口改动配置时，已经确认过的服务地址不能被替换。
        self.profile.update(base_url="https://new.invalid/v1")
        self.bindings["target"] = "other"
        for role in self.bindings:
            client.complete(role, "系统", "样例")
        self.assertEqual([r.url.host for r in self.requests], ["127.0.0.1", "other.invalid", "session.invalid"])
        self.assertEqual(
            [json.loads(r.content)["model"] for r in self.requests], ["local-test", "second", "third"]
        )
        for req, kind in zip(self.requests, ("vault", "env", "input"), strict=True):
            self.assertEqual(req.headers["authorization"], f"Bearer test-{kind}-secret")
            self.assertNotIn(b"secret", req.content)

    def test_configuration_and_credentials_fail_before_request(self):
        with self.assertRaises(StudyModelError):
            StudyModels(self.config, {"target": "main"}, transport=self.transport)
        with self.assertRaises(StudyModelError):
            StudyModels(self.config, {**self.bindings, "target": "missing"}, transport=self.transport)
        self.profile["base_url"] = "http://outside.invalid/v1"
        with self.assertRaises(StudyModelError):
            self.client()
        self.profile["base_url"] = "https://outside.invalid/v1"
        with self.assertRaises(StudyModelError):
            self.client()
        self.profile["key_id"] = "c" * 32
        self.vault.side_effect = ValueError("test-hidden-secret")
        with self.assertRaises(StudyModelError) as error:
            self.client()
        self.assertNotIn("test-hidden-secret", str(error.exception))
        self.assertEqual(self.requests, [])

    def test_failures_are_sanitized_and_not_retried(self):
        self.profile["key_id"] = "a" * 32
        secret = "test-vault-secret"
        self.answers = [
            httpx.Response(302, headers={"location": "https://outside.invalid/v1"}, text=secret),
            httpx.Response(401, text=secret),
            httpx.ReadTimeout(secret),
            httpx.ConnectError(secret),
            httpx.Response(200, text=secret),
            httpx.Response(200, json={"choices": []}),
            reply(""),
            reply(None),
            reply({"not": "text"}),
            reply("reflected " + secret),
            reply(model=secret),
            httpx.Response(200, json={"choices": [{"message": {"content": "test", "tool_calls": [1]}}]}),
            httpx.Response(200, json={"choices": [{"message": {"content": "test"}, "finish_reason": "length"}]}),
        ]
        client = self.client()
        with self.assertRaises(StudyModelError):
            client.complete("missing", "系统", "样例")
        for i in range(len(self.answers)):
            with self.subTest(i=i), self.assertRaises(StudyModelError) as error:
                client.complete("target", "系统", "样例")
            self.assertNotIn(secret, str(error.exception))
            self.assertEqual(len(self.requests), i + 1)
        self.assertTrue(all(r.url.host == "127.0.0.1" for r in self.requests))

    def test_final_content_and_counts(self):
        self.answers = [
            httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": "  答案 ", "reasoning_content": "not-for-output"}}],
                    "model": "remote-v2",
                    "usage": {"prompt_tokens": 2, "completion_tokens": 4},
                },
            ),
            reply(usage={"prompt_tokens": True, "completion_tokens": -1, "total_tokens": 9}),
            reply(usage="unknown"),
        ]
        client = self.client()
        result = client.complete("builder", "系统", "样例")
        self.assertEqual(
            result,
            {
                "text": "  答案 ",
                "model": "remote-v2",
                "prompt_tokens": 2,
                "completion_tokens": 4,
                "total_tokens": 6,
            },
        )
        result = client.complete("target", "系统", "样例")
        self.assertIsNone(result["prompt_tokens"])
        self.assertIsNone(result["completion_tokens"])
        self.assertEqual(result["total_tokens"], 9)
        self.assertIsNone(client.complete("evaluator", "系统", "样例")["total_tokens"])

    def test_flash_options_and_cache(self):
        self.profile.update(model="deepseek-flash", base_url="https://api.deepseek.com/v1", key_id="a" * 32)
        self.answers = [
            reply(usage={"prompt_tokens": 100, "completion_tokens": 40, "prompt_cache_hit_tokens": 50}),
            reply(),
        ]
        result = self.client().complete("builder", "role", "prompt")
        body = json.loads(self.requests[0].content)
        self.assertEqual(body["thinking"], {"type": "disabled"})
        self.assertEqual(body["max_tokens"], 1024)
        self.assertEqual(body["temperature"], 0)
        self.assertEqual(flash_range([result]), [211 / 1e6, 422 / 1e6])
        self.assertIsNone(flash_range([{**result, "prompt_cache_hit_tokens": 111}]))
        self.profile["base_url"] = "https://example.invalid/v1"
        self.client().complete("builder", "role", "prompt")
        self.assertNotIn("thinking", json.loads(self.requests[1].content))

    def test_workflow_per_role_sampling_and_distinct_local_seeds(self):
        self.answers = [reply() for _ in range(3)]
        client = self.client()
        client.sampling = {
            "builder": {"temperature": 0.7, "top_p": 0.95},
            "evaluator": {"temperature": 0.2, "top_p": 0.95},
        }
        client.local_seed = {"evaluator": 2000042}
        rows = [client.complete(role, "test", "synthetic") for role in ("builder", "evaluator", "evaluator")]
        requests = [json.loads(r.content) for r in self.requests]
        self.assertEqual([r.get("seed") for r in requests], [None, 2000042, 2000043])
        self.assertEqual([r.get("local_seed") for r in rows], [None, 2000042, 2000043])
        self.assertEqual([r["temperature"] for r in requests], [0.7, 0.2, 0.2])
        self.assertTrue(all(r["top_p"] == 0.95 for r in requests))

    def test_estimate_is_all_or_nothing(self):
        self.bindings["builder"] = "other"
        prices = {"main": {"input": 1.0, "output": 2.0}, "other": {"input": 2.0, "output": 4.0}}
        rows = [{"role": r, "prompt_tokens": 300, "completion_tokens": 100} for r in self.bindings]
        self.assertAlmostEqual(estimate(self.bindings, prices, rows), 0.002)
        self.assertIsNone(estimate(self.bindings, prices, []))
        self.assertIsNone(estimate(self.bindings, {"main": prices["main"]}, rows))
        self.assertIsNone(estimate(self.bindings, prices, rows + [{"role": "builder", "total_tokens": 1}]))
        for invalid in (None, True, -1, float("nan"), "missing", float("inf")):
            with self.subTest(value=invalid):
                self.assertIsNone(estimate(self.bindings, prices, [{**rows[0], "completion_tokens": invalid}]))
                bad = {"main": {**prices["main"], "input": invalid}}
                self.assertIsNone(estimate(self.bindings, bad, rows[:1]))
        self.assertEqual(estimate(self.bindings, {"main": {"input": 0, "output": 0}}, rows[:1]), 0.0)
