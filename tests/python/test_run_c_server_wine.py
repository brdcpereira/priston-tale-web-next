from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "run_c_server_wine.sh"
ASSET_FILES = (
    "server.exe",
    "SDL2.dll",
    "server.ini",
    "BlessCastle.dat",
    "Top10.ini",
)
ASSET_DIRS = ("char", "Field", "GameServer", "Bellatra", "PostBox", "FuncBox")


def make_source(path: Path) -> None:
    path.mkdir(parents=True)
    for name in ASSET_FILES:
        (path / name).write_bytes(f"source-{name}".encode())
    for name in ASSET_DIRS:
        (path / name).mkdir()
        (path / name / "model.bin").write_bytes(b"model")
    (path / "DataServer").mkdir()
    (path / "DataServer" / "secret.dat").write_bytes(b"must-not-copy")


def run_script(*args: str, env: dict[str, str] | None = None, timeout: int = 30):
    merged = os.environ.copy()
    merged.update(env or {})
    return subprocess.run(
        [str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=merged,
    )


def port_in_use(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def wait_until(predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return predicate()


class HelperOptionTests(unittest.TestCase):
    def test_help_lists_examples_and_exits_zero(self):
        result = run_script("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for option in ("--runtime-dir", "--no-web", "--stop", "--refresh-assets"):
            self.assertIn(option, result.stdout)

    def test_unknown_option_is_rejected(self):
        result = run_script("--does-not-exist")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("opção desconhecida", result.stderr)

    def test_invalid_site_port_is_rejected(self):
        for value in ("abc", "0", "70000"):
            with self.subTest(value=value):
                result = run_script("--site-port", value)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("porta inválida", result.stderr)

    def test_stop_without_instance_is_quiet(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / "runtime"
            result = run_script("--runtime-dir", str(runtime), "--stop")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Nada em execução", result.stdout)


class PrepareTests(unittest.TestCase):
    def test_prepare_creates_isolated_copy_without_source_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            runtime = Path(tmp) / "runtime"
            make_source(source)
            result = run_script(
                "--source",
                str(source),
                "--runtime-dir",
                str(runtime),
                "--prepare-only",
                env={"PT_C_SERVER_WINE": "/nonexistent-wine"},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Ambiente preparado", result.stdout)
            self.assertTrue((runtime / "server.exe").is_file())
            self.assertEqual(
                (runtime / "server.exe").read_bytes(), b"source-server.exe"
            )
            for name in ASSET_DIRS:
                target = runtime / name
                self.assertTrue(target.is_dir())
                self.assertFalse(target.is_symlink())
                self.assertEqual(
                    (target / "model.bin").read_bytes(), b"model"
                )
            self.assertTrue((runtime / "DataServer").is_dir())
            self.assertEqual(list((runtime / "DataServer").iterdir()), [])
            self.assertFalse((runtime / "DataServer" / "secret.dat").exists())
            self.assertTrue((runtime / ".assets-ready").is_file())

    def test_prepare_keeps_runtime_data_and_refresh_replaces_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            runtime = Path(tmp) / "runtime"
            make_source(source)
            common = ("--source", str(source), "--runtime-dir", str(runtime), "--prepare-only")
            self.assertEqual(run_script(*common).returncode, 0)

            account = runtime / "DataServer" / "account.dat"
            account.write_bytes(b"player")
            keep = runtime / "extra.txt"
            keep.write_text("keep", encoding="utf-8")
            (source / "char" / "model.bin").write_bytes(b"v2")
            (source / "server.exe").write_bytes(b"v2")

            result = run_script(*common)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (runtime / "char" / "model.bin").read_bytes(), b"model"
            )
            self.assertEqual(
                (runtime / "server.exe").read_bytes(), b"source-server.exe"
            )
            self.assertEqual(account.read_bytes(), b"player")

            result = run_script(*common, "--refresh-assets")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (runtime / "char" / "model.bin").read_bytes(), b"v2"
            )
            self.assertEqual((runtime / "server.exe").read_bytes(), b"v2")
            self.assertEqual(account.read_bytes(), b"player")
            self.assertEqual(keep.read_text(encoding="utf-8"), "keep")

    def test_missing_source_fails_before_creating_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / "runtime"
            result = run_script(
                "--source",
                str(Path(tmp) / "missing"),
                "--runtime-dir",
                str(runtime),
                "--prepare-only",
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("fonte não encontrada", result.stderr)
            self.assertFalse(runtime.exists())

    def test_missing_required_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            runtime = Path(tmp) / "runtime"
            source.mkdir()
            (source / "server.ini").write_text("", encoding="utf-8")
            result = run_script(
                "--source",
                str(source),
                "--runtime-dir",
                str(runtime),
                "--prepare-only",
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("obrigatório ausente", result.stderr)
            self.assertFalse(runtime.exists())


class RunningInstanceTests(unittest.TestCase):
    def setUp(self):
        if port_in_use(10007) or port_in_use(10017):
            self.skipTest("portas 10007/10017 em uso")

    def _write_stub_wine(self, tmp: Path) -> Path:
        stub = tmp / "stub_server.py"
        stub.write_text(
            "import selectors, socket\n"
            "sel = selectors.DefaultSelector()\n"
            "for port in (10007, 10017):\n"
            "    s = socket.socket()\n"
            "    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
            "    s.bind(('127.0.0.1', port))\n"
            "    s.listen(5)\n"
            "    s.setblocking(False)\n"
            "    sel.register(s, selectors.EVENT_READ)\n"
            "while True:\n"
            "    for key, _ in sel.select(timeout=1):\n"
            "        conn, _ = key.fileobj.accept()\n"
            "        conn.close()\n",
            encoding="utf-8",
        )
        wine = tmp / "fake-wine"
        wine.write_text(
            f"#!/usr/bin/env bash\nexec {sys.executable} {stub} \"$@\"\n",
            encoding="utf-8",
        )
        wine.chmod(0o755)
        return wine

    def test_port_conflict_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            runtime = Path(tmp) / "runtime"
            make_source(source)
            wine = self._write_stub_wine(Path(tmp))
            with socket.socket() as busy:
                busy.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    busy.bind(("127.0.0.1", 10007))
                    busy.listen(1)
                except OSError:
                    self.skipTest("não foi possível ocupar a porta 10007")
                result = run_script(
                    "--source",
                    str(source),
                    "--runtime-dir",
                    str(runtime),
                    "--no-web",
                    env={
                        "PT_C_SERVER_WINE": str(wine),
                        "PT_C_SERVER_READY_TIMEOUT": "5",
                    },
                )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("porta 10007 já está em uso", result.stderr)

    def test_start_and_signal_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "source"
            runtime = tmp_path / "runtime"
            make_source(source)
            wine = self._write_stub_wine(tmp_path)
            env = os.environ.copy()
            env.update(
                {
                    "PT_C_SERVER_WINE": str(wine),
                    "PT_C_SERVER_READY_TIMEOUT": "10",
                    "DISPLAY": env.get("DISPLAY") or ":0",
                }
            )
            stdout_path = tmp_path / "stdout.txt"
            stderr_path = tmp_path / "stderr.txt"
            with stdout_path.open("w", encoding="utf-8") as out_file, (
                stderr_path.open("w", encoding="utf-8")
            ) as err_file:
                proc = subprocess.Popen(
                    [
                        str(SCRIPT),
                        "--source",
                        str(source),
                        "--runtime-dir",
                        str(runtime),
                        "--no-web",
                    ],
                    stdout=out_file,
                    stderr=err_file,
                    text=True,
                    env=env,
                )
                try:
                    ready = wait_until(
                        lambda: "Servidor C++ legado (Wine) pronto"
                        in stdout_path.read_text(encoding="utf-8")
                        and port_in_use(10007)
                        and port_in_use(10017),
                        timeout=10,
                    )
                    self.assertTrue(
                        ready, "script não iniciou o stub do servidor"
                    )
                    self.assertIsNone(proc.poll())
                    proc.send_signal(signal.SIGTERM)
                    proc.wait(timeout=10)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=5)
            stdout = stdout_path.read_text(encoding="utf-8")
            stderr = stderr_path.read_text(encoding="utf-8")
            self.assertIn(proc.returncode, (0, 130, -signal.SIGTERM), stderr)
            self.assertTrue(
                wait_until(
                    lambda: not port_in_use(10007) and not port_in_use(10017),
                    timeout=5,
                ),
                "portas continuaram abertas após encerrar o script",
            )
            self.assertFalse((runtime / "server.pid").exists())
            self.assertIn("Servidor C++ legado (Wine) pronto", stdout)


if __name__ == "__main__":
    unittest.main()
