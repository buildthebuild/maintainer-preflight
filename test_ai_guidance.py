import io
import json
import os
import unittest
import urllib.error
from unittest import mock

from ai_guidance import apply_guidance, validate_guidance
from preflight import audit, main


class ValidateTests(unittest.TestCase):
    def test_drops_unknown_ids(self):
        allowed = {"readme", "license"}
        raw = {
            "remediation": [
                {"id": "readme", "guidance": "Write a README."},
                {"id": "invented", "guidance": "Should drop."},
            ],
            "top_fixes": [
                {"id": "license", "reason": "Add a license."},
                {"id": "nope", "reason": "drop"},
            ],
        }
        result = validate_guidance(raw, allowed)
        self.assertEqual([item["id"] for item in result["remediation"]], ["readme"])
        self.assertEqual([item["id"] for item in result["top_fixes"]], ["license"])
        self.assertIn("invented", result["dropped_ids"])
        self.assertIn("nope", result["dropped_ids"])


class ApplyGuidanceTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        self.root = Path(__file__).resolve().parent
        self.report = audit(self.root)
        self.warnings = []

    def warn(self, message):
        self.warnings.append(message)

    def test_no_key_skips_network(self):
        env = {"XAI_API_KEY": "", "GROK_API_KEY": ""}
        with mock.patch.dict(os.environ, env, clear=False):
            os.environ.pop("XAI_API_KEY", None)
            os.environ.pop("GROK_API_KEY", None)
            with mock.patch("ai_guidance._post_chat") as post:
                out = apply_guidance(dict(self.report), self.root.__class__(self.root), warn=self.warn)
                post.assert_not_called()
        self.assertNotIn("ai_guidance", out)
        self.assertTrue(any("No XAI_API_KEY" in w for w in self.warnings))

    def test_cli_ai_flag_without_key_keeps_exit_code(self):
        stderr = io.StringIO()
        stdout = io.StringIO()
        env = {}
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch("sys.stderr", stderr), mock.patch("sys.stdout", stdout):
                code = main([".", "--ai-guidance", "--json"])
        self.assertIn(code, (0, 1))
        self.assertIn("No XAI_API_KEY", stderr.getvalue())
        payload = json.loads(stdout.getvalue())
        self.assertIn("findings", payload)
        self.assertNotIn("ai_guidance", payload)

    def test_retries_429_then_falls_back(self):
        key_env = {"XAI_API_KEY": "test-key", "GROK_API_KEY": ""}
        error = urllib.error.HTTPError("https://api.x.ai/v1/chat/completions", 429, "rate", hdrs=None, fp=None)
        with mock.patch.dict(os.environ, key_env, clear=False):
            with mock.patch("ai_guidance.time.sleep") as sleeper:
                with mock.patch("ai_guidance._post_chat", side_effect=error):
                    out = apply_guidance(dict(self.report), self.root.__class__(self.root), warn=self.warn)
        self.assertNotIn("ai_guidance", out)
        self.assertEqual(sleeper.call_count, 2)
        self.assertTrue(any("429" in w for w in self.warnings))

    def test_mocked_success_filters_ids(self):
        payload = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "remediation": [
                            {"id": "readme", "guidance": "Keep README current."},
                            {"id": "ghost", "guidance": "drop me"},
                        ],
                        "top_fixes": [{"id": "license", "reason": "License is required."}],
                    })
                }
            }]
        }
        key_env = {"XAI_API_KEY": "test-key"}
        with mock.patch.dict(os.environ, key_env, clear=False):
            with mock.patch("ai_guidance._post_chat", return_value=(200, payload)):
                with mock.patch("ai_guidance.save_cache"):
                    with mock.patch("ai_guidance.load_cache", return_value={}):
                        out = apply_guidance(dict(self.report), self.root.__class__(self.root), warn=self.warn)
        ids = {item["id"] for item in out["ai_guidance"]["remediation"]}
        self.assertEqual(ids, {"readme"})
        self.assertIn("ghost", out["ai_guidance"]["dropped_ids"])


if __name__ == "__main__":
    unittest.main()
