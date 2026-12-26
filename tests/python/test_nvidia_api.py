from __future__ import annotations

import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.nvidia_api import (
    DEFAULT_MODEL,
    MissingApiKey,
    api_key,
    api_key_name,
    build_payload,
    main,
    query,
    request_headers,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class NvidiaApiTests(unittest.TestCase):
    def test_api_key_requires_environment(self):
        self.assertEqual(api_key({"NVIDIA_API_KEY": " abc "}), "abc")
        self.assertEqual(api_key({"apikey": " def "}), "def")
        self.assertEqual(
            api_key({"NVIDIA_API_KEY": "first", "apikey": "second"}),
            "first",
        )
        self.assertEqual(api_key_name({"apikey": "x"}), "apikey")
        self.assertIsNone(api_key_name({}))
        with self.assertRaises(MissingApiKey):
            api_key({})
        with self.assertRaises(MissingApiKey):
            api_key({"NVIDIA_API_KEY": "   "})

    def test_build_payload_and_headers(self):
        payload = build_payload(
            "hello", model="test-model", max_tokens=10, thinking=True
        )
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(
            payload["messages"], [{"role": "user", "content": "hello"}]
        )
        self.assertEqual(payload["max_tokens"], 10)
        self.assertTrue(payload["chat_template_kwargs"]["enable_thinking"])
        self.assertEqual(
            request_headers("secret"),
            {
                "Authorization": "Bearer secret",
                "Content-Type": "application/json",
            },
        )
        self.assertEqual(
            build_payload("hi")["model"], DEFAULT_MODEL
        )

    def test_query_uses_opener_without_network(self):
        seen = {}

        def opener(request, timeout):
            seen["request"] = request
            seen["timeout"] = timeout
            return FakeResponse(
                {"choices": [{"message": {"content": "result"}}]}
            )

        self.assertEqual(
            query(
                "prompt",
                key="secret",
                opener=opener,
                timeout=7,
                model="m",
                max_tokens=3,
            ),
            "result",
        )
        self.assertEqual(seen["timeout"], 7)
        self.assertEqual(
            seen["request"].headers["Authorization"], "Bearer secret"
        )
        payload = json.loads(seen["request"].data)
        self.assertEqual(payload["model"], "m")
        self.assertEqual(payload["max_tokens"], 3)

    def test_query_rejects_empty_choices(self):
        def opener(request, timeout):
            return FakeResponse({"choices": []})

        with self.assertRaises(ValueError):
            query("prompt", key="secret", opener=opener)

    def test_main_check_key_hides_value(self):
        output = io.StringIO()
        with patch.dict(
            os.environ, {"apikey": "super-secret"}, clear=True
        ), redirect_stdout(output):
            self.assertEqual(main(["--check-key"]), 0)
        self.assertIn("apikey: set", output.getvalue())
        self.assertNotIn("super-secret", output.getvalue())

    def test_main_missing_key_reports_name(self):
        error = io.StringIO()
        with patch.dict(os.environ, {}, clear=True), redirect_stderr(error):
            self.assertEqual(main(["hello"]), 2)
        self.assertIn("NVIDIA_API_KEY", error.getvalue())


if __name__ == "__main__":
    unittest.main()
