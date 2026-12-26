from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from server.monitor import (
    DEFAULT_API_PORT,
    DEFAULT_BRIDGE_PORT,
    DEFAULT_GAME_PORT,
    DEFAULT_MONITOR_PORT,
    DEFAULT_SITE_PORT,
    REPO_ROOT,
    HostMetrics,
    LogBuffer,
    ManagedProcess,
    MonitorHTTPServer,
    MonitorManager,
    ProcSample,
    ProcessOperationError,
    ProcessSpec,
    build_process_specs,
    classify_log_level,
    cpu_percent,
    get_free_port,
    host_cpu_percent,
    is_port_free,
    is_port_listening,
    parse_args,
    parse_cpu_times,
    parse_meminfo,
    port_conflicts,
    read_proc_sample,
    read_audit_entries,
    resolve_data_root,
    tail_lines,
)
from server.world import NpcDefinition, load_world_catalog


def wait_until(predicate, timeout=5.0, interval=0.02):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(interval)
    return predicate()


def dummy_spec(name="demo", label="Demo", *extra, env=None, ports=()):
    command = (
        sys.executable,
        "-u",
        "-c",
        "import time; print('ready', flush=True); time.sleep(60)",
        *extra,
    )
    return ProcessSpec(name, label, command, REPO_ROOT, env or {}, ports)


def http_request(url, method="GET", body=None, headers=None):
    data = None if body is None else json.dumps(body).encode("utf-8")
    request_headers = dict(headers or {})
    if body is not None and "Content-Type" not in request_headers:
        request_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        url, data=data, headers=request_headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


class LogBufferTests(unittest.TestCase):
    def test_classify_log_level(self):
        self.assertEqual(classify_log_level("Traceback (most recent call last)"), "error")
        self.assertEqual(classify_log_level("ERROR: boom"), "error")
        self.assertEqual(classify_log_level("WARNING: careful"), "warn")
        self.assertEqual(classify_log_level("DEBUG detail"), "debug")
        self.assertEqual(classify_log_level("listening on port"), "info")

    def test_append_query_limit_filter_and_last_seq(self):
        buffer = LogBuffer(max_lines=3)
        first = buffer.append("server", "hello\n")
        second = buffer.append("site", "WARNING: slow")
        third = buffer.append("server", "DEBUG tick", "debug")
        fourth = buffer.append("site", "custom", "custom")
        self.assertEqual([first["seq"], second["seq"], third["seq"], fourth["seq"]], [1, 2, 3, 4])
        self.assertEqual(buffer.last_seq, 4)
        entries = buffer.query()
        self.assertEqual([entry["seq"] for entry in entries], [2, 3, 4])
        self.assertEqual(entries[-1]["level"], "custom")
        self.assertEqual(buffer.query(after=2, limit=10), [entries[1], entries[2]])
        self.assertEqual([entry["seq"] for entry in buffer.query(after=1, limit=1)], [4])
        self.assertEqual([entry["seq"] for entry in buffer.query(source="site")], [2, 4])
        self.assertEqual(buffer.query(limit=0), [])
        self.assertEqual(entries[-1]["text"], "custom")

    def test_max_lines_validation(self):
        with self.assertRaises(ValueError):
            LogBuffer(0)


class MetricsTests(unittest.TestCase):
    def test_parse_meminfo(self):
        total, available = parse_meminfo(
            "MemTotal: 1000 kB\nMemFree: 100 kB\nMemAvailable: 400 kB\n"
        )
        self.assertEqual(total, 1000 * 1024)
        self.assertEqual(available, 400 * 1024)
        total, available = parse_meminfo(
            "MemTotal: 1000 kB\nMemFree: 100 kB\nBuffers: 50 kB\nCached: 25 kB\n"
        )
        self.assertEqual(total, 1000 * 1024)
        self.assertEqual(available, 175 * 1024)
        self.assertEqual(parse_meminfo("invalid"), (0, 0))

    def test_cpu_helpers(self):
        self.assertEqual(cpu_percent(10, 60, 1.0, 100), 50.0)
        self.assertEqual(cpu_percent(60, 10, 1.0, 100), 0.0)
        self.assertEqual(cpu_percent(0, 10, 0, 100), 0.0)
        self.assertEqual(cpu_percent(0, 10, 1.0, 0), 0.0)
        self.assertEqual(parse_cpu_times("cpu  100 10 20 70 5"), (205, 75))
        self.assertEqual(parse_cpu_times("cpu0 1 2 3 4"), None)
        self.assertIsNone(parse_cpu_times("cpu 1 2 3"))
        self.assertIsNone(parse_cpu_times("intr 1 2"))
        self.assertIsNone(parse_cpu_times("cpu a b c d"))
        self.assertIsNone(host_cpu_percent(None, (100, 50)))
        self.assertIsNone(host_cpu_percent((100, 50), (100, 50)))
        self.assertEqual(host_cpu_percent((100, 80), (200, 155)), 25.0)

    def test_read_proc_sample_and_host_metrics(self):
        sample = read_proc_sample(os.getpid())
        self.assertIsNotNone(sample)
        if sample is not None:
            self.assertGreaterEqual(sample.cpu_ticks, 0)
            self.assertGreater(sample.rss_bytes, 0)
        self.assertIsNone(read_proc_sample(-1))
        metrics = HostMetrics()
        snapshot = metrics.snapshot()
        for key in (
            "cpuPercent",
            "memoryPercent",
            "memoryUsedMb",
            "memoryTotalMb",
            "loadAverage",
            "uptimeSeconds",
        ):
            self.assertIn(key, snapshot)
        self.assertTrue(snapshot["memoryTotalMb"] > 0)

    def test_port_helpers(self):
        let_port = get_free_port()
        self.assertGreater(let_port, 0)
        self.assertTrue(is_port_free("127.0.0.1", 0))
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        try:
            self.assertTrue(is_port_listening(port))
            self.assertFalse(is_port_free("127.0.0.1", port))
            self.assertEqual(port_conflicts("127.0.0.1", [port, get_free_port()]), [port])
        finally:
            server.close()
        self.assertTrue(wait_until(lambda: not is_port_listening(port), timeout=2))
        self.assertFalse(is_port_listening(0))
        self.assertEqual(port_conflicts("127.0.0.1", []), [])


class ManagedProcessTests(unittest.TestCase):
    def test_start_stop_restart_metrics_and_logs(self):
        logs = LogBuffer()
        ticks = [100]
        timestamps = [10.0]

        def sample_reader(pid):
            ticks[0] += 100
            return ProcSample(ticks[0], 5 * 1048576)

        def monotonic():
            timestamps[0] += 1.0
            return timestamps[0]

        process = ManagedProcess(
            ProcessSpec(
                "demo",
                "Demo",
                (sys.executable, "-u", "-c", "import time; print('ready', flush=True); time.sleep(60)"),
                REPO_ROOT,
                {"PT_MONITOR_TEST_ENV": "1"},
                (1234,),
            ),
            logs,
            port_check=lambda port: port == 1234,
            sample_reader=sample_reader,
            monotonic=monotonic,
        )
        self.assertTrue(process.start())
        self.assertFalse(process.start())
        self.assertTrue(wait_until(lambda: any(entry["text"] == "ready" for entry in logs.query())))
        snapshot = process.snapshot()
        self.assertEqual(snapshot["status"], "running")
        self.assertIsNotNone(snapshot["pid"])
        self.assertEqual(snapshot["rssMb"], 5.0)
        self.assertEqual(snapshot["ports"], [{"port": 1234, "listening": True}])
        self.assertEqual(snapshot["cpuPercent"], None)
        process.snapshot()
        self.assertEqual(process.snapshot()["cpuPercent"], 100.0)
        self.assertTrue(process.stop())
        self.assertFalse(process.stop())
        self.assertFalse(process.is_alive())
        stopped = process.snapshot()
        self.assertEqual(stopped["status"], "stopped")
        self.assertIsNone(stopped["pid"])
        self.assertEqual(stopped["ports"], [{"port": 1234, "listening": False}])
        self.assertTrue(process.restart())
        self.assertEqual(process.snapshot()["restarts"], 1)
        self.assertTrue(process.is_alive())
        self.assertTrue(process.stop())

    def test_exit_code_and_spawn_failure(self):
        logs = LogBuffer()
        process = ManagedProcess(
            ProcessSpec(
                "boom",
                "Boom",
                (sys.executable, "-u", "-c", "import sys; print('boom', flush=True); sys.exit(3)"),
            ),
            logs,
        )
        self.assertTrue(process.start())
        self.assertTrue(
            wait_until(
                lambda: process.snapshot()["status"] == "crashed"
                and any(
                    "exited with code 3" in entry["text"]
                    for entry in logs.query()
                )
            )
        )
        snapshot = process.snapshot()
        self.assertEqual(snapshot["returncode"], 3)
        self.assertIsNone(snapshot["pid"])
        self.assertTrue(any("boom" in entry["text"] for entry in logs.query()))
        self.assertTrue(any("exited with code 3" in entry["text"] for entry in logs.query()))
        failing = ManagedProcess(
            ProcessSpec("missing", "Missing", ("/definitely/not/a/command",)), logs
        )
        with self.assertRaises(ProcessOperationError):
            failing.start()
        failed = failing.snapshot()
        self.assertEqual(failed["status"], "error")
        self.assertIsNotNone(failed["error"])
        self.assertFalse(failing.stop())
        self.assertEqual(failing.snapshot()["status"], "stopped")

    @unittest.skipUnless(os.name == "posix", "SIGTERM test is POSIX specific")
    def test_stop_kills_on_timeout(self):
        logs = LogBuffer()
        process = ManagedProcess(
            ProcessSpec(
                "stubborn",
                "Stubborn",
                (
                    sys.executable,
                    "-u",
                    "-c",
                    "import signal,sys,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                    "print('ready', flush=True); time.sleep(60)",
                ),
            ),
            logs,
        )
        self.assertTrue(process.start())
        self.assertTrue(wait_until(lambda: any(entry["text"] == "ready" for entry in logs.query())))
        self.assertTrue(process.stop(timeout=0.2))
        self.assertEqual(process.snapshot()["status"], "stopped")
        self.assertTrue(any("killing process" in entry["text"] for entry in logs.query()))


class AuditTests(unittest.TestCase):
    def test_tail_lines_reads_last_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.jsonl"
            path.write_text(
                "".join(f'{{"n":{index}}}\n' for index in range(300)),
                encoding="utf-8",
            )
            self.assertEqual(
                tail_lines(path, 3),
                ['{"n":297}', '{"n":298}', '{"n":299}'],
            )
            self.assertEqual(tail_lines(path, 0), [])
            self.assertEqual(tail_lines(Path(tmp) / "missing", 3), [])

    def test_read_audit_entries_skips_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.jsonl"
            path.write_text(
                '{"n":1}\nbad\n[1,2]\n{"n":3}\n', encoding="utf-8"
            )
            self.assertEqual(
                [entry["n"] for entry in read_audit_entries(path, 10)],
                [1, 3],
            )


class ManagerAndHttpTests(unittest.TestCase):
    def make_manager(self, command_extra=()):
        specs = [
            dummy_spec("server", "Servidor", *command_extra, ports=(10007, 10017)),
            dummy_spec("site", "Site", *command_extra, ports=(8080,)),
        ]
        logs = LogBuffer()
        manager = MonitorManager(
            specs,
            logs,
            site_url="http://127.0.0.1:8080/",
            port_check=lambda port: port in (10007, 10017, 8080),
            sample_reader=lambda pid: ProcSample(10, 1024 * 1024),
        )
        return manager, logs

    def test_manager_actions_and_status(self):
        manager, logs = self.make_manager()
        results = manager.start_all()
        self.assertTrue(all(item["ok"] for item in results.values()))
        self.assertTrue(manager.process("server").is_alive())
        status = manager.status()
        self.assertTrue(status["healthy"])
        self.assertEqual([process["id"] for process in status["processes"]], ["server", "site"])
        self.assertEqual(status["links"], {"site": "http://127.0.0.1:8080/"})
        self.assertEqual(status["ports"], {"10007": True, "10017": True, "8080": True})
        self.assertIn("lastSeq", status["logs"])
        self.assertTrue(any("$" in entry["text"] for entry in logs.query()))
        restart = manager.action("restart", "server")
        self.assertEqual(restart, {"ok": True, "action": "restart", "target": "server", "changed": True})
        self.assertEqual(manager.process("server").snapshot()["restarts"], 1)
        stop = manager.action("stop", "site")
        self.assertEqual(stop["ok"], True)
        self.assertFalse(manager.process("site").is_alive())
        self.assertFalse(manager.status()["healthy"])
        start = manager.action("start", "site")
        self.assertEqual(start["ok"], True)
        self.assertTrue(manager.process("site").is_alive())
        self.assertEqual(manager.action("restart_all")["ok"], True)
        self.assertTrue(manager.status()["healthy"])
        self.assertEqual(manager.action("stop_all")["ok"], True)
        self.assertFalse(manager.process("server").is_alive())
        self.assertFalse(manager.process("site").is_alive())
        with self.assertRaises(ValueError):
            manager.action("nope")
        with self.assertRaises(ValueError):
            manager.action("start")
        with self.assertRaises(ValueError):
            manager.action("start", "nope")
        with self.assertRaises(ValueError):
            manager.action("start_all", "server")
        manager.stop_all()

    def test_manager_reports_start_failure(self):
        manager = MonitorManager(
            [ProcessSpec("bad", "Bad", ("/definitely/not/a/command",))],
            LogBuffer(),
        )
        result = manager.action("start", "bad")
        self.assertFalse(result["ok"])
        self.assertIn("error", result)
        result = manager.action("start_all")
        self.assertFalse(result["ok"])
        self.assertFalse(result["results"]["bad"]["ok"])

    def test_http_api_and_security(self):
        manager, _ = self.make_manager()
        manager.start_all()
        httpd = MonitorHTTPServer(("127.0.0.1", 0), manager)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"
        try:
            status, headers, body = http_request(base + "/")
            self.assertEqual(status, 200)
            self.assertIn(b"PT Monitor", body)
            self.assertIn("Content-Security-Policy", headers)
            self.assertEqual(headers.get("Cache-Control"), "no-store")
            status, _, body = http_request(base + "/", method="HEAD")
            self.assertEqual(status, 200)
            self.assertEqual(body, b"")
            status, _, body = http_request(base + "/api/health")
            self.assertEqual((status, json.loads(body)), (200, {"ok": True}))
            status, _, body = http_request(base + "/favicon.ico")
            self.assertEqual((status, body), (204, b""))
            status, headers, body = http_request(base + "/app/")
            self.assertEqual(status, 200)
            self.assertIn(b"Priston Tale", body)
            self.assertIn("script-src 'self'", headers.get("Content-Security-Policy", ""))
            self.assertEqual(headers.get("Cache-Control"), "no-store")
            status, headers, body = http_request(base + "/")
            self.assertIn(b'id="open-api-ui"', body)
            self.assertIn(b'href="/app/"', body)
            self.assertIn("Abrir HTML".encode("utf-8"), body)
            status, headers, body = http_request(base + "/app/app.js")
            self.assertEqual(status, 200)
            self.assertIn("javascript", headers.get("Content-Type", ""))
            status, headers, body = http_request(base + "/app/styles.css")
            self.assertEqual(status, 200)
            self.assertIn("text/css", headers.get("Content-Type", ""))
            status, _, _ = http_request(base + "/app/nope.js")
            self.assertEqual(status, 404)
            status, _, _ = http_request(base + "/app/%2e%2e/server/api.py")
            self.assertEqual(status, 404)
            status, _, body = http_request(base + "/api/status")
            data = json.loads(body)
            self.assertEqual(status, 200)
            self.assertTrue(data["healthy"])
            status, _, body = http_request(base + "/api/logs?after=0&limit=5&source=server")
            logs = json.loads(body)
            self.assertEqual(status, 200)
            self.assertTrue(all(entry["source"] == "server" for entry in logs["entries"]))
            self.assertLessEqual(len(logs["entries"]), 5)
            status, _, body = http_request(base + "/api/logs?after=bad")
            self.assertEqual(status, 400)
            status, _, body = http_request(
                base + "/api/action", method="POST", body={"action": "restart", "target": "site"}
            )
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(body)["ok"])
            status, _, _ = http_request(
                base + "/api/action",
                method="POST",
                body={"action": "start"},
                headers={"Content-Type": "text/plain"},
            )
            self.assertEqual(status, 415)
            status, _, _ = http_request(
                base + "/api/action",
                method="POST",
                body={"action": "start"},
                headers={"Origin": "http://evil.example"},
            )
            self.assertEqual(status, 403)
            request = urllib.request.Request(
                base + "/api/action",
                data=b"{bad",
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(request, timeout=5)
            self.assertEqual(error.exception.code, 400)
            status, _, body = http_request(base + "/api/action", method="POST", body={"action": "bad"})
            self.assertEqual(status, 400)
            self.assertFalse(json.loads(body)["ok"])
            status, _, body = http_request(base + "/api/action", method="POST", body={"action": "start"})
            self.assertEqual(status, 400)
            status, _, _ = http_request(base + "/nope")
            self.assertEqual(status, 404)
            status, _, _ = http_request(base + "/api/action", method="POST", body=[])
            self.assertEqual(status, 400)
            status, _, _ = http_request(base + "/api/action", method="POST", body={"action": 1})
            self.assertEqual(status, 400)
            status, _, _ = http_request(base + "/api/action", method="POST", body={"action": "start", "target": 1})
            self.assertEqual(status, 400)
            status, _, _ = http_request(base + "/api/action", method="OPTIONS")
            self.assertEqual(status, 405)
            status, _, _ = http_request(base + "/other", method="POST", body={"action": "stop_all"})
            self.assertEqual(status, 404)
            response = urllib.request.urlopen(
                urllib.request.Request(
                    base + "/api/action",
                    data=json.dumps({"action": "stop_all"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"},
                    method="POST",
                ),
                timeout=5,
            )
            self.assertEqual(response.status, 200)
            response.close()
            self.assertFalse(manager.process("server").is_alive())
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=2)
            manager.stop_all()


    def test_audit_manager_and_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "drop_audit.jsonl"
            path.write_text(
                json.dumps({"audit_id": "x", "value": 1}) + "\n",
                encoding="utf-8",
            )
            manager = MonitorManager(
                [], LogBuffer(), audit_paths={"drops": path}
            )
            self.assertEqual(
                manager.audit("drops", 10)["entries"][0]["audit_id"], "x"
            )
            with self.assertRaises(ValueError):
                manager.audit("nope")
            httpd = MonitorHTTPServer(("127.0.0.1", 0), manager)
            port = httpd.server_address[1]
            thread = threading.Thread(
                target=httpd.serve_forever,
                kwargs={"poll_interval": 0.05},
                daemon=True,
            )
            thread.start()
            base = f"http://127.0.0.1:{port}"
            try:
                status, _, body = http_request(
                    base + "/api/audit?name=drops&limit=10"
                )
                data = json.loads(body)
                self.assertEqual(status, 200)
                self.assertTrue(data["ok"])
                self.assertEqual(data["entries"][0]["audit_id"], "x")
                self.assertEqual(data["path"], str(path))
                status, _, _ = http_request(
                    base + "/api/audit?name=nope"
                )
                self.assertEqual(status, 400)
                status, _, _ = http_request(
                    base + "/api/audit?name=drops&limit=bad"
                )
                self.assertEqual(status, 400)
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_world_catalog_defaults_and_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "world.json"
            manager = MonitorManager([], LogBuffer(), world_path=path)
            default = manager.world_catalog()
            self.assertTrue(default["configured"])
            self.assertEqual(default["path"], str(path))
            self.assertTrue(default["catalog"])
            payload = {
                "npcs": [
                    {
                        "name": "Solo",
                        "model_name": "s.ini",
                        "spawn_offset": [1, 2, 3],
                        "monster": True,
                        "life_max": 9,
                    }
                ]
            }
            saved = manager.save_world_catalog(payload)
            self.assertEqual(saved["path"], str(path))
            self.assertEqual(load_world_catalog(path)[0].name, "Solo")
            self.assertEqual(
                manager.world_catalog()["catalog"][0]["name"], "Solo"
            )
            with self.assertRaises(ValueError):
                manager.save_world_catalog({"npcs": []})
            with self.assertRaises(ValueError):
                manager.save_world_catalog({"npcs": [{}]})
            other = MonitorManager([], LogBuffer())
            self.assertIsNone(other.world_catalog()["path"])
            with self.assertRaises(ValueError):
                other.save_world_catalog(payload)

    def test_world_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "world.json"
            manager = MonitorManager([], LogBuffer(), world_path=path)
            httpd = MonitorHTTPServer(("127.0.0.1", 0), manager)
            port = httpd.server_address[1]
            thread = threading.Thread(
                target=httpd.serve_forever,
                kwargs={"poll_interval": 0.05},
                daemon=True,
            )
            thread.start()
            base = f"http://127.0.0.1:{port}"
            try:
                status, _, body = http_request(base + "/api/world")
                data = json.loads(body)
                self.assertEqual(status, 200)
                self.assertTrue(data["ok"])
                self.assertEqual(data["path"], str(path))
                self.assertTrue(data["catalog"])
                payload = {
                    "npcs": [
                        NpcDefinition(
                            "Solo", "s.ini", spawn_offset=(1, 2, 3)
                        ).to_dict()
                    ]
                }
                status, _, body = http_request(
                    base + "/api/world", method="POST", body=payload
                )
                self.assertEqual(status, 200)
                self.assertTrue(json.loads(body)["ok"])
                self.assertEqual(load_world_catalog(path)[0].name, "Solo")
                status, _, _ = http_request(
                    base + "/api/world",
                    method="POST",
                    body=payload,
                    headers={"Content-Type": "text/plain"},
                )
                self.assertEqual(status, 415)
                status, _, _ = http_request(
                    base + "/api/world",
                    method="POST",
                    body={"npcs": [{}]},
                )
                self.assertEqual(status, 400)
                status, _, _ = http_request(
                    base + "/api/world",
                    method="POST",
                    body=payload,
                    headers={"Origin": "http://evil.example"},
                )
                self.assertEqual(status, 403)
            finally:
                httpd.shutdown()
                httpd.server_close()


    def test_game_api_proxy(self):
        import http.server

        manager, _ = self.make_manager()
        httpd = MonitorHTTPServer(("127.0.0.1", 0), manager)
        port = httpd.server_address[1]
        thread = threading.Thread(
            target=httpd.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        thread.start()
        base = f"http://127.0.0.1:{port}"

        class Stub(http.server.BaseHTTPRequestHandler):
            calls = []

            def log_message(self, *args):
                pass

            def _reply(self, method):
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw = self.rfile.read(length) if length else b""
                body = json.loads(raw.decode("utf-8")) if raw else None
                type(self).calls.append(
                    {
                        "method": method,
                        "path": self.path,
                        "auth": self.headers.get("Authorization"),
                        "contentType": self.headers.get("Content-Type"),
                        "body": body,
                    }
                )
                status = 201 if self.path == "/api/accounts" and method == "POST" else 200
                payload = json.dumps(
                    {"ok": True, "echo": type(self).calls[-1]}
                ).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_GET(self):
                self._reply("GET")

            def do_POST(self):
                self._reply("POST")

            def do_PUT(self):
                self._reply("PUT")

            def do_DELETE(self):
                self._reply("DELETE")

        stub = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stub)
        stub_port = stub.server_address[1]
        stub_thread = threading.Thread(
            target=stub.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        stub_thread.start()
        try:
            status, _, body = http_request(base + "/api/game")
            self.assertEqual(status, 200)
            self.assertFalse(json.loads(body)["gameApi"]["configured"])
            status, _, body = http_request(base + "/api/game/status")
            self.assertEqual(status, 503)
            status, _, _ = http_request(
                base + "/api/game/accounts",
                method="POST",
                body={"account": "x"},
                headers={"Origin": "http://evil.example"},
            )
            self.assertEqual(status, 403)
            status, _, _ = http_request(base + "/api/game/other")
            self.assertEqual(status, 503)
            status, _, _ = http_request(base + "/api/gamefoo")
            self.assertEqual(status, 404)
            status, _, _ = http_request(
                base + "/api/game/accounts", method="DELETE"
            )
            self.assertEqual(status, 503)
            status, _, _ = http_request(
                base + "/api/game/characters/foo",
                method="PUT",
                body={"x": 1},
            )
            self.assertEqual(status, 503)
            self.assertEqual(Stub.calls, [])

            manager.game_api_port = stub_port
            manager.api_token = "proxy-token"
            status, _, body = http_request(base + "/api/game")
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(body)["gameApi"]["configured"])
            status, _, body = http_request(
                base + "/api/game/status?x=1&y=2"
            )
            self.assertEqual(status, 200)
            echo = json.loads(body)["echo"]
            self.assertEqual(echo["method"], "GET")
            self.assertEqual(echo["path"], "/api/status?x=1&y=2")
            self.assertEqual(echo["auth"], "Bearer proxy-token")
            status, _, body = http_request(
                base + "/api/game/accounts",
                method="POST",
                body={"account": "player"},
            )
            self.assertEqual(status, 201)
            echo = json.loads(body)["echo"]
            self.assertEqual(echo["method"], "POST")
            self.assertEqual(echo["body"], {"account": "player"})
            self.assertEqual(echo["contentType"], "application/json")
            status, _, body = http_request(
                base + "/api/game/accounts/u/characters/h/record",
                method="PUT",
                body={"record_base64": "AA=="},
            )
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["echo"]["method"], "PUT")
            status, _, body = http_request(
                base + "/api/game/world/npcs/9", method="DELETE"
            )
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["echo"]["method"], "DELETE")
            manager.game_api_port = get_free_port()
            status, _, body = http_request(base + "/api/game/status")
            self.assertEqual(status, 502)
            self.assertFalse(json.loads(body)["ok"])
            with self.assertRaises(ValueError):
                manager.game_api_request("GET", "/not-api")
        finally:
            stub.shutdown()
            stub.server_close()
            stub_thread.join(timeout=2)
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=2)


class CliTests(unittest.TestCase):
    def test_parse_args_and_build_specs(self):
        args = parse_args(
            [
                "--host",
                "127.0.0.1",
                "--monitor-port",
                "9090",
                "--site-port",
                "9091",
                "--game-port",
                "9092",
                "--bridge-port",
                "9093",
                "--api-port",
                "9094",
                "--data-root",
                "/tmp/pt-data",
                "--name-list",
                "/tmp/pt-names",
                "--no-browser",
                "--log-level",
                "DEBUG",
                "--max-log-lines",
                "50",
            ]
        )
        self.assertEqual(args.monitor_port, 9090)
        self.assertEqual(args.site_port, 9091)
        self.assertEqual(args.game_port, 9092)
        self.assertEqual(args.bridge_port, 9093)
        self.assertEqual(args.api_port, 9094)
        self.assertEqual(args.data_root, Path("/tmp/pt-data"))
        self.assertEqual(args.name_list, Path("/tmp/pt-names"))
        self.assertTrue(args.no_browser)
        self.assertEqual(args.log_level, "DEBUG")
        self.assertEqual(args.max_log_lines, 50)
        specs = build_process_specs(args)
        self.assertEqual([spec.id for spec in specs], ["server", "site"])
        server = specs[0]
        self.assertIn("--port", server.command)
        self.assertIn("9092", server.command)
        self.assertIn("--ws-port", server.command)
        self.assertIn("9093", server.command)
        self.assertIn("--api-port", server.command)
        self.assertIn("9094", server.command)
        self.assertIn("PT_API_TOKEN", server.env)
        self.assertTrue(server.env["PT_API_TOKEN"])
        self.assertIn("--data-root", server.command)
        self.assertIn("/tmp/pt-data", server.command)
        self.assertIn("--name-list", server.command)
        self.assertIn("/tmp/pt-names", server.command)
        self.assertEqual(server.ports, (9092, 9093, 9094))
        site = specs[1]
        self.assertEqual(site.env, {"PT_GAME_PORTS": "9092"})
        self.assertEqual(site.ports, (9091,))
        self.assertEqual(site.cwd, REPO_ROOT)

    def test_defaults_and_resolve_data_root(self):
        args = parse_args([])
        self.assertEqual(args.monitor_port, DEFAULT_MONITOR_PORT)
        self.assertEqual(args.site_port, DEFAULT_SITE_PORT)
        self.assertEqual(args.game_port, DEFAULT_GAME_PORT)
        self.assertEqual(args.bridge_port, DEFAULT_BRIDGE_PORT)
        self.assertEqual(args.api_port, DEFAULT_API_PORT)
        self.assertFalse(args.no_browser)
        self.assertEqual(resolve_data_root(Path("/tmp/x/server.ini"), None), Path("/tmp/x/DataServer"))
        self.assertEqual(resolve_data_root(Path("/tmp/x/server.ini"), Path("/tmp/custom")), Path("/tmp/custom"))
        specs = build_process_specs(args)
        self.assertNotIn("--name-list", specs[0].command)
        self.assertIn("--api-port", specs[0].command)
        self.assertIn(str(DEFAULT_API_PORT), specs[0].command)
        self.assertEqual(
            specs[0].ports,
            (DEFAULT_GAME_PORT, DEFAULT_BRIDGE_PORT, DEFAULT_API_PORT),
        )
        self.assertTrue(specs[0].env["PT_API_TOKEN"])
        args.api_port = 0
        specs = build_process_specs(args)
        self.assertNotIn("--api-port", specs[0].command)
        self.assertEqual(
            specs[0].ports, (DEFAULT_GAME_PORT, DEFAULT_BRIDGE_PORT)
        )
        self.assertNotIn("PT_API_TOKEN", specs[0].env)

    def test_start_script_rejects_busy_port(self):
        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        busy_port = blocker.getsockname()[1]
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "start.py"),
                    "--no-browser",
                    "--game-port",
                    str(busy_port),
                    "--bridge-port",
                    str(get_free_port()),
                    "--site-port",
                    str(get_free_port()),
                    "--monitor-port",
                    str(get_free_port()),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=5,
            )
        finally:
            blocker.close()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Porta(s) em uso", result.stderr)
        self.assertIn(str(busy_port), result.stderr)

    @unittest.skipUnless(hasattr(signal, "SIGTERM"), "SIGTERM required")
    def test_start_script_integration(self):
        monitor_port = get_free_port()
        site_port = get_free_port()
        game_port = get_free_port()
        bridge_port = get_free_port()
        api_port = get_free_port()
        while len(
            {monitor_port, site_port, game_port, bridge_port, api_port}
        ) < 5:
            monitor_port = get_free_port()
            site_port = get_free_port()
            game_port = get_free_port()
            bridge_port = get_free_port()
            api_port = get_free_port()
        with tempfile.TemporaryDirectory() as tmp:
            data_root = Path(tmp) / "DataServer"
            command = [
                sys.executable,
                str(REPO_ROOT / "start.py"),
                "--no-browser",
                "--host",
                "127.0.0.1",
                "--monitor-port",
                str(monitor_port),
                "--site-port",
                str(site_port),
                "--game-port",
                str(game_port),
                "--bridge-port",
                str(bridge_port),
                "--api-port",
                str(api_port),
                "--data-root",
                str(data_root),
                "--name-list",
                str(Path(tmp) / "NameList"),
                "--log-level",
                "WARNING",
            ]
            process = subprocess.Popen(
                command,
                cwd=str(REPO_ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            base = f"http://127.0.0.1:{monitor_port}"
            try:
                def healthy():
                    try:
                        status, _, body = http_request(base + "/api/status")
                        return status == 200 and json.loads(body).get("healthy")
                    except Exception:
                        return False

                self.assertTrue(wait_until(healthy, timeout=15), "start.py did not become healthy")
                status, _, body = http_request(f"http://127.0.0.1:{site_port}/version.txt")
                self.assertEqual(status, 200)
                self.assertTrue(body.strip())
                self.assertTrue(is_port_listening(game_port))
                self.assertTrue(is_port_listening(bridge_port))
                self.assertTrue(wait_until(lambda: is_port_listening(api_port), timeout=10))
                status, _, body = http_request(base + "/api/game/health")
                self.assertEqual((status, json.loads(body)["ok"]), (200, True))
                status, _, body = http_request(base + "/api/game/status")
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)["port"], game_port)
                status, _, body = http_request(
                    base + "/api/game/accounts",
                    method="POST",
                    body={"account": "apiuser"},
                )
                self.assertEqual(status, 201)
                status, _, body = http_request(base + "/api/game/accounts")
                self.assertEqual(json.loads(body)["accounts"], ["apiuser"])
                status, _, body = http_request(
                    base + "/api/game/accounts",
                    method="POST",
                    body={"account": "x"},
                    headers={"Origin": "http://evil.example"},
                )
                self.assertEqual(status, 403)
                status, _, body = http_request(
                    base + "/api/action",
                    method="POST",
                    body={"action": "stop_all"},
                )
                self.assertEqual(status, 200)
                self.assertTrue(json.loads(body)["ok"])
                status, _, body = http_request(base + "/api/status")
                self.assertEqual(status, 200)
                self.assertFalse(
                    any(
                        item["status"] == "running"
                        for item in json.loads(body)["processes"]
                    )
                )
                self.assertTrue(
                    wait_until(lambda: not is_port_listening(game_port), timeout=10),
                    f"port {game_port} still listening",
                )
                self.assertTrue(
                    wait_until(lambda: not is_port_listening(site_port), timeout=10),
                    f"port {site_port} still listening",
                )
                status, _, body = http_request(
                    base + "/api/action",
                    method="POST",
                    body={"action": "start_all"},
                )
                self.assertEqual(status, 200)
                self.assertTrue(json.loads(body)["ok"])
                self.assertTrue(wait_until(healthy, timeout=15))
                process.send_signal(signal.SIGTERM)
                output, _ = process.communicate(timeout=15)
                self.assertEqual(process.returncode, 0, output)
                self.assertTrue(
                    wait_until(lambda: not is_port_listening(game_port), timeout=10),
                    f"port {game_port} still listening",
                )
                self.assertTrue(
                    wait_until(lambda: not is_port_listening(site_port), timeout=10),
                    f"port {site_port} still listening",
                )
                self.assertTrue(
                    wait_until(lambda: not is_port_listening(bridge_port), timeout=10),
                    f"port {bridge_port} still listening",
                )
                self.assertTrue(
                    wait_until(lambda: not is_port_listening(api_port), timeout=10),
                    f"port {api_port} still listening",
                )
            finally:
                if process.poll() is None:
                    process.send_signal(signal.SIGTERM)
                    try:
                        process.communicate(timeout=15)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.communicate(timeout=5)


if __name__ == "__main__":
    unittest.main()
