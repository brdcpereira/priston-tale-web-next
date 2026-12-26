from __future__ import annotations

import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.git_login import (  # noqa: E402
    apply_login_form,
    configure,
    login_via_browser,
    main,
    validate_identity,
)


class ValidateIdentityTests(unittest.TestCase):
    def test_strips_and_accepts(self):
        self.assertEqual(
            validate_identity("  Ana  ", " ana@example.com "),
            ("Ana", "ana@example.com"),
        )

    def test_rejects_empty_name(self):
        with self.assertRaises(ValueError):
            validate_identity("  ", "ana@example.com")

    def test_rejects_invalid_email(self):
        for email in ("", "ana.example.com"):
            with self.assertRaises(ValueError):
                validate_identity("Ana", email)


class ConfigureTests(unittest.TestCase):
    def git(self, repo: Path, *args: str) -> str:
        result = subprocess.run(
            ["git", *args],
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()

    def test_configure_writes_local_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.git(repo, "init", "-q")
            self.assertEqual(
                configure("Ana", "ana@example.com", repo=repo),
                ("Ana", "ana@example.com"),
            )
            self.assertEqual(self.git(repo, "config", "user.name"), "Ana")
            self.assertEqual(
                self.git(repo, "config", "user.email"),
                "ana@example.com",
            )

    def test_configure_uses_runner(self):
        calls = []

        def runner(command, **kwargs):
            calls.append((command, kwargs))
            return subprocess.CompletedProcess(command, 0)

        configure(
            "Ana",
            "ana@example.com",
            repo=Path("/tmp/example"),
            runner=runner,
        )
        self.assertEqual(
            calls,
            [
                (
                    ["git", "config", "--local", "user.name", "Ana"],
                    {"cwd": Path("/tmp/example"), "check": True},
                ),
                (
                    [
                        "git",
                        "config",
                        "--local",
                        "user.email",
                        "ana@example.com",
                    ],
                    {"cwd": Path("/tmp/example"), "check": True},
                ),
            ],
        )


class BrowserLoginTests(unittest.TestCase):
    def test_apply_login_form_saves_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            identity, message = apply_login_form(
                {"name": ["Ana"], "email": ["ana@example.com"]},
                repo=repo,
            )
            self.assertEqual(identity, ("Ana", "ana@example.com"))
            self.assertIn("salva", message)
            result = subprocess.run(
                ["git", "config", "user.email"],
                cwd=repo,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(result.stdout.strip(), "ana@example.com")

    def test_apply_login_form_rejects_invalid_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            identity, message = apply_login_form(
                {"name": [""], "email": ["ana@example.com"]},
                repo=repo,
            )
            self.assertIsNone(identity)
            self.assertIn("Falha", message)

    def test_login_via_browser_receives_form(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)

            def open_browser(url):
                def post():
                    data = urllib.parse.urlencode(
                        {"name": "Ana", "email": "ana@example.com"}
                    ).encode()
                    urllib.request.urlopen(
                        url + "login", data=data, timeout=5
                    ).read()

                threading.Thread(target=post, daemon=True).start()
                return True

            identity = login_via_browser(
                repo=repo, open_browser=open_browser, timeout=5
            )
            self.assertEqual(identity, ("Ana", "ana@example.com"))


class MainTests(unittest.TestCase):
    def test_main_configures_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            code = main(
                [
                    "--repo",
                    str(repo),
                    "--name",
                    "Ana",
                    "--email",
                    "ana@example.com",
                ]
            )
            self.assertEqual(code, 0)
            result = subprocess.run(
                ["git", "config", "user.name"],
                cwd=repo,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(result.stdout.strip(), "Ana")

    def test_main_rejects_invalid_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            code = main(
                [
                    "--repo",
                    str(repo),
                    "--name",
                    "",
                    "--email",
                    "ana@example.com",
                ]
            )
            self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
