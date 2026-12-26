from __future__ import annotations

import argparse
import collections
import http.server
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence, cast

from .admin_client import (
    AdminClientError,
    AdminCredentials,
    load_admin_credentials,
    run_admin_command,
)

from .monitor_ui import MONITOR_HTML
from .world import (
    DEFAULT_WORLD_CATALOG,
    load_world_catalog,
    parse_world_catalog,
    world_catalog_to_json,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
API_CLIENT_DIR = REPO_ROOT / "api-client"
DEFAULT_CONFIG = REPO_ROOT / "[project]" / "dist" / "server" / "server.ini"
SITE_SCRIPT = REPO_ROOT / "[project]" / "src" / "web" / "serve.py"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_GAME_PORT = 10007
DEFAULT_BRIDGE_PORT = 10017
DEFAULT_API_PORT = 10018
DEFAULT_SITE_PORT = 8080
DEFAULT_MONITOR_PORT = 8088


def _sysconf(name: str, default: int) -> int:
    try:
        return int(os.sysconf(name))
    except (AttributeError, ValueError, OSError):
        return default


CLOCK_TICKS = _sysconf("SC_CLK_TCK", 100)
PAGE_SIZE = _sysconf("SC_PAGE_SIZE", 4096)


def classify_log_level(text: str) -> str:
    upper = text.upper()
    if any(token in upper for token in ("TRACEBACK", "ERROR", "CRITICAL", "EXCEPTION")):
        return "error"
    if "WARNING" in upper or "WARN" in upper:
        return "warn"
    if "DEBUG" in upper:
        return "debug"
    return "info"


class LogBuffer:
    def __init__(self, max_lines: int = 4000) -> None:
        if max_lines < 1:
            raise ValueError("max_lines must be >= 1")
        self._lines: collections.deque[dict[str, Any]] = collections.deque(maxlen=max_lines)
        self._lock = threading.Lock()
        self._next_seq = 1

    def append(self, source: str, text: str, level: str | None = None) -> dict[str, Any]:
        clean = text.rstrip("\r\n")
        entry: dict[str, Any] = {
            "seq": 0,
            "time": time.time(),
            "source": source,
            "level": level or classify_log_level(clean),
            "text": clean,
        }
        with self._lock:
            entry["seq"] = self._next_seq
            self._next_seq += 1
            self._lines.append(entry)
        return entry

    def query(self, after: int = 0, limit: int = 300, source: str | None = None) -> list[dict[str, Any]]:
        if limit < 1:
            return []
        with self._lock:
            entries = [
                dict(entry)
                for entry in self._lines
                if entry["seq"] > after and (source is None or entry["source"] == source)
            ]
        return entries[-limit:]

    @property
    def last_seq(self) -> int:
        with self._lock:
            return self._next_seq - 1


@dataclass(frozen=True)
class ProcSample:
    cpu_ticks: int
    rss_bytes: int


def read_proc_sample(pid: int) -> ProcSample | None:
    try:
        raw = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    except OSError:
        return None
    end = raw.rfind(")")
    if end < 0:
        return None
    fields = raw[end + 2 :].split()
    if len(fields) < 22:
        return None
    try:
        ticks = int(fields[11]) + int(fields[12])
        rss_pages = int(fields[21])
    except ValueError:
        return None
    return ProcSample(ticks, max(0, rss_pages) * PAGE_SIZE)


def cpu_percent(previous_ticks: int, current_ticks: int, elapsed_seconds: float, clock_ticks: int = CLOCK_TICKS) -> float:
    if elapsed_seconds <= 0 or clock_ticks <= 0:
        return 0.0
    delta = max(0, current_ticks - previous_ticks)
    return round(delta / clock_ticks / elapsed_seconds * 100.0, 1)


def parse_meminfo(text: str) -> tuple[int, int]:
    values: dict[str, int] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        parts = rest.split()
        if not parts or not parts[0].isdigit():
            continue
        multiplier = 1024 if len(parts) > 1 and parts[1].lower() == "kb" else 1
        values[key] = int(parts[0]) * multiplier
    total = values.get("MemTotal", 0)
    available = values.get(
        "MemAvailable",
        values.get("MemFree", 0) + values.get("Buffers", 0) + values.get("Cached", 0),
    )
    return total, available


def read_memory_info() -> tuple[int, int]:
    try:
        return parse_meminfo(Path("/proc/meminfo").read_text(encoding="ascii"))
    except OSError:
        return 0, 0


def parse_cpu_times(line: str) -> tuple[int, int] | None:
    parts = line.split()
    if not parts or parts[0] != "cpu":
        return None
    try:
        values = [int(value) for value in parts[1:]]
    except ValueError:
        return None
    if len(values) < 4:
        return None
    idle = values[3] + (values[4] if len(values) > 4 else 0)
    return sum(values), idle


def read_host_cpu_times() -> tuple[int, int] | None:
    try:
        with open("/proc/stat", encoding="ascii") as fp:
            for line in fp:
                if line.startswith("cpu "):
                    return parse_cpu_times(line)
    except OSError:
        pass
    return None


def host_cpu_percent(previous: tuple[int, int] | None, current: tuple[int, int] | None) -> float | None:
    if previous is None or current is None:
        return None
    total_delta = current[0] - previous[0]
    idle_delta = current[1] - previous[1]
    if total_delta <= 0:
        return None
    percent = (1.0 - idle_delta / total_delta) * 100.0
    return round(max(0.0, min(100.0, percent)), 1)


def read_uptime() -> float | None:
    try:
        return float(Path("/proc/uptime").read_text(encoding="ascii").split()[0])
    except (OSError, ValueError, IndexError):
        return None


class HostMetrics:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._last_cpu: tuple[int, int] | None = None
        self._lock = threading.Lock()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            current = read_host_cpu_times()
            cpu = host_cpu_percent(self._last_cpu, current)
            self._last_cpu = current
        total, available = read_memory_info()
        used = max(0, total - available)
        load = list(os.getloadavg()) if hasattr(os, "getloadavg") else []
        return {
            "cpuPercent": cpu,
            "memoryPercent": round(used / total * 100.0, 1) if total else None,
            "memoryUsedMb": round(used / 1048576, 1) if total else None,
            "memoryTotalMb": round(total / 1048576, 1) if total else None,
            "loadAverage": [round(value, 2) for value in load],
            "uptimeSeconds": read_uptime(),
        }


def is_port_listening(port: int, host: str = DEFAULT_HOST) -> bool:
    if port <= 0:
        return False
    if os.path.exists("/proc/net/tcp"):
        for path in ("/proc/net/tcp", "/proc/net/tcp6"):
            try:
                lines = Path(path).read_text(encoding="ascii").splitlines()[1:]
            except OSError:
                continue
            for line in lines:
                parts = line.split()
                if len(parts) < 4 or parts[3] != "0A":
                    continue
                try:
                    local_port = int(parts[1].rsplit(":", 1)[1], 16)
                except (ValueError, IndexError):
                    continue
                if local_port == port:
                    return True
        return False
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.2)
        return sock.connect_ex((host, port)) == 0


def get_free_port(host: str = DEFAULT_HOST) -> int:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def is_port_free(host: str, port: int) -> bool:
    if port == 0:
        return True
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def port_conflicts(host: str, ports: Sequence[int]) -> list[int]:
    return sorted({port for port in ports if port and not is_port_free(host, port)})


class ProcessOperationError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProcessSpec:
    id: str
    label: str
    command: tuple[str, ...]
    cwd: Path = REPO_ROOT
    env: dict[str, str] = field(default_factory=dict)
    ports: tuple[int, ...] = ()


class ManagedProcess:
    def __init__(
        self,
        spec: ProcessSpec,
        logs: LogBuffer,
        *,
        popen_factory: Callable[..., subprocess.Popen[str]] = subprocess.Popen,
        port_check: Callable[[int], bool] = is_port_listening,
        sample_reader: Callable[[int], ProcSample | None] = read_proc_sample,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.spec = spec
        self.logs = logs
        self._popen_factory = popen_factory
        self._port_check = port_check
        self._sample_reader = sample_reader
        self._monotonic = monotonic
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None
        self._stopping = False
        self.status = "stopped"
        self.pid: int | None = None
        self.returncode: int | None = None
        self.error: str | None = None
        self.started_at: float | None = None
        self.stopped_at: float | None = None
        self.restarts = 0
        self._last_cpu_sample: tuple[float, int] | None = None

    def start(self) -> bool:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return False
            env = os.environ.copy()
            env.update({"PYTHONUNBUFFERED": "1"})
            env.update(self.spec.env)
            kwargs: dict[str, Any] = {
                "cwd": str(self.spec.cwd),
                "env": env,
                "stdout": subprocess.PIPE,
                "stderr": subprocess.STDOUT,
                "text": True,
                "bufsize": 1,
            }
            if os.name == "posix":
                kwargs["start_new_session"] = True
            self.logs.append(self.spec.id, "$ " + " ".join(self.spec.command), "info")
            try:
                proc = self._popen_factory(list(self.spec.command), **kwargs)
            except OSError as exc:
                self.status = "error"
                self.error = str(exc)
                self.pid = None
                self.returncode = None
                self.stopped_at = time.time()
                self.logs.append(self.spec.id, f"failed to start: {exc}", "error")
                raise ProcessOperationError(str(exc)) from exc
            self._proc = proc
            self.pid = proc.pid
            self.returncode = None
            self.error = None
            self.status = "running"
            self.started_at = time.time()
            self.stopped_at = None
            self._stopping = False
            self._last_cpu_sample = None
            reader = threading.Thread(
                target=self._pump_output,
                args=(proc,),
                name=f"pt-monitor-{self.spec.id}",
                daemon=True,
            )
            self._reader = reader
        reader.start()
        return True

    def _pump_output(self, proc: subprocess.Popen[str]) -> None:
        stream = proc.stdout
        try:
            if stream is not None:
                for raw in stream:
                    if raw:
                        self.logs.append(self.spec.id, raw)
        except (OSError, ValueError):
            pass
        finally:
            try:
                if stream is not None:
                    stream.close()
            except OSError:
                pass
            try:
                code = proc.wait()
            except OSError:
                code = proc.poll()
            notify = False
            with self._lock:
                if self._proc is proc:
                    self.returncode = code
                    if not self._stopping:
                        self.status = "exited" if code == 0 else "crashed"
                        self.stopped_at = time.time()
                        self._proc = None
                        self.pid = None
                        self._last_cpu_sample = None
                        notify = True
            if notify:
                level = "info" if code == 0 else "error"
                self.logs.append(self.spec.id, f"process exited with code {code}", level)

    def stop(self, timeout: float = 5.0) -> bool:
        with self._lock:
            proc = self._proc
            if proc is None:
                if self.status == "error":
                    self.status = "stopped"
                return False
            if proc.poll() is not None:
                self.returncode = proc.returncode
                self._proc = None
                self.pid = None
                self.status = "stopped"
                self.stopped_at = time.time()
                self._last_cpu_sample = None
                return False
            self._stopping = True
            self.logs.append(self.spec.id, "stopping process", "info")
        try:
            proc.terminate()
        except OSError:
            pass
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.logs.append(self.spec.id, "timeout; killing process", "warn")
            try:
                proc.kill()
            except OSError:
                pass
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                pass
        with self._lock:
            code = proc.poll()
            if self._proc is proc:
                self.returncode = code
                self.status = "stopped"
                self.stopped_at = time.time()
                self._proc = None
                self.pid = None
                self._last_cpu_sample = None
                self._stopping = False
            reader = self._reader
        self.logs.append(self.spec.id, f"process stopped (code {code})", "info")
        if reader is not None and reader is not threading.current_thread():
            reader.join(timeout=1.0)
        return True

    def restart(self, timeout: float = 5.0) -> bool:
        self.stop(timeout=timeout)
        started = self.start()
        if started:
            with self._lock:
                self.restarts += 1
        return started

    def is_alive(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def snapshot(self) -> dict[str, Any]:
        now = time.time()
        mono = self._monotonic()
        with self._lock:
            proc = self._proc
            alive = proc is not None and proc.poll() is None
            status = self.status
            started_at = self.started_at
            stopped_at = self.stopped_at
            returncode = self.returncode
            error = self.error
            restarts = self.restarts
            last_sample = self._last_cpu_sample
            if proc is not None and not alive and status == "running":
                code = proc.poll()
                status = "exited" if code == 0 else "crashed"
                returncode = code
            pid = proc.pid if alive and proc is not None else None
        cpu = None
        rss_mb = None
        if alive and pid is not None:
            sample = self._sample_reader(pid)
            if sample is not None:
                rss_mb = round(sample.rss_bytes / 1048576, 1)
                if last_sample is not None:
                    previous_mono, previous_ticks = last_sample
                    cpu = cpu_percent(previous_ticks, sample.cpu_ticks, mono - previous_mono)
                with self._lock:
                    if self._proc is proc:
                        self._last_cpu_sample = (mono, sample.cpu_ticks)
        ports = [
            {"port": port, "listening": bool(self._port_check(port)) if alive else False}
            for port in self.spec.ports
        ]
        uptime = round(now - started_at, 1) if alive and started_at is not None else 0
        return {
            "id": self.spec.id,
            "label": self.spec.label,
            "status": status,
            "pid": pid,
            "returncode": returncode,
            "error": error,
            "restarts": restarts,
            "startedAt": started_at,
            "stoppedAt": stopped_at,
            "uptimeSeconds": uptime,
            "cpuPercent": cpu,
            "rssMb": rss_mb,
            "ports": ports,
        }


class MonitorManager:
    ACTIONS = ("start", "stop", "restart", "start_all", "stop_all", "restart_all")

    def __init__(
        self,
        specs: Sequence[ProcessSpec],
        logs: LogBuffer | None = None,
        *,
        metrics: HostMetrics | None = None,
        site_url: str | None = None,
        world_path: Path | None = None,
        audit_paths: dict[str, Path] | None = None,
        admin_credentials: AdminCredentials | None = None,
        game_api_port: int | None = None,
        api_token: str | None = None,
        **process_kwargs: Any,
    ) -> None:
        self.specs = {spec.id: spec for spec in specs}
        self.order = [spec.id for spec in specs]
        self.logs = logs or LogBuffer()
        self.metrics = metrics or HostMetrics()
        self.site_url = site_url
        self.world_path = world_path
        self.audit_paths = dict(audit_paths or {})
        self.admin_credentials = admin_credentials
        self.game_api_port = game_api_port
        self.api_token = api_token
        self.processes = {
            spec.id: ManagedProcess(spec, self.logs, **process_kwargs) for spec in specs
        }
        self.started_at = time.time()

    def audit(self, name: str, limit: int = 100) -> dict[str, Any]:
        path = self.audit_paths.get(name)
        if path is None:
            raise ValueError(f"unknown audit: {name}")
        limit = max(1, min(limit, 500))
        return {
            "name": name,
            "path": str(path),
            "entries": read_audit_entries(path, limit),
        }

    def world_catalog(self) -> dict[str, Any]:
        if self.world_path is not None and self.world_path.is_file():
            catalog = load_world_catalog(self.world_path)
        else:
            catalog = DEFAULT_WORLD_CATALOG
        return {
            "path": str(self.world_path) if self.world_path is not None else None,
            "configured": self.world_path is not None,
            "catalog": [definition.to_dict() for definition in catalog],
        }

    def save_world_catalog(self, payload: object) -> dict[str, Any]:
        if self.world_path is None:
            raise ValueError("world catalog path is not configured")
        catalog = parse_world_catalog(payload)
        if not catalog:
            raise ValueError("world catalog must not be empty")
        self.world_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.world_path.with_suffix(self.world_path.suffix + ".tmp")
        temporary.write_text(
            world_catalog_to_json(catalog), encoding="utf-8"
        )
        os.replace(temporary, self.world_path)
        return {
            "path": str(self.world_path),
            "catalog": [definition.to_dict() for definition in catalog],
        }

    def process(self, process_id: str) -> ManagedProcess:
        try:
            return self.processes[process_id]
        except KeyError:
            raise ValueError(f"unknown process: {process_id}") from None

    def start(self, process_id: str) -> bool:
        return self.process(process_id).start()

    def stop(self, process_id: str) -> bool:
        return self.process(process_id).stop()

    def restart(self, process_id: str) -> bool:
        return self.process(process_id).restart()

    def start_all(self) -> dict[str, dict[str, Any]]:
        results: dict[str, dict[str, Any]] = {}
        for process_id in self.order:
            try:
                results[process_id] = {"ok": True, "changed": self.start(process_id)}
            except ProcessOperationError as exc:
                results[process_id] = {"ok": False, "error": str(exc)}
        return results

    def stop_all(self) -> dict[str, dict[str, Any]]:
        return {
            process_id: {"ok": True, "changed": self.stop(process_id)}
            for process_id in reversed(self.order)
        }

    def restart_all(self) -> dict[str, dict[str, Any]]:
        self.stop_all()
        return self.start_all()

    def action(self, action: str, target: str | None = None) -> dict[str, Any]:
        if action not in self.ACTIONS:
            raise ValueError(f"unknown action: {action}")
        if action in ("start", "stop", "restart"):
            if not target:
                raise ValueError("target is required")
            proc = self.process(target)
            try:
                changed = getattr(proc, action)()
            except ProcessOperationError as exc:
                return {"ok": False, "action": action, "target": target, "error": str(exc)}
            return {"ok": True, "action": action, "target": target, "changed": changed}
        if target:
            raise ValueError("target is not allowed for this action")
        if action == "start_all":
            results = self.start_all()
        elif action == "stop_all":
            results = self.stop_all()
        else:
            results = self.restart_all()
        ok = all(item.get("ok", True) for item in results.values())
        return {"ok": ok, "action": action, "results": results}

    def send_admin_command(
        self, game_port: int, command_text: str, timeout: float = 3.0
    ) -> dict[str, Any]:
        """Runs an admin command on the game server.

        The command is delivered by an authenticated loopback client
        (``admin_client``): a real login as the configured admin character,
        not a raw packet. Credentials come from ``--admin-client``/the JSON
        file next to the data root, or the ``PT_ADMIN_*`` environment
        variables.
        """
        if self.admin_credentials is None:
            return {
                "ok": False,
                "error": (
                    "admin client not configured; create "
                    "admin_client.json next to your data root or set "
                    "PT_ADMIN_USER/PT_ADMIN_PASSWORD/PT_ADMIN_CHARACTER"
                ),
            }
        try:
            result = run_admin_command(
                "127.0.0.1",
                game_port,
                command_text,
                self.admin_credentials,
                timeout=timeout,
            )
        except AdminClientError as exc:
            return {"ok": False, "error": str(exc)}
        if not result.get("ok"):
            return {"ok": False, "error": result.get("error", "command failed")}
        lines = result.get("lines", [])
        return {
            "ok": True,
            "lines": lines,
            "response": "\n".join(lines),
        }

    def game_api_request(
        self,
        method: str,
        path: str,
        query: str = "",
        payload: dict[str, Any] | None = None,
        timeout: float = 10.0,
    ) -> tuple[int, dict[str, Any]]:
        """Forward one request to the game process HTTP API."""
        if not self.game_api_port or not self.api_token:
            return 503, {"ok": False, "error": "game API not configured"}
        if not path.startswith("/api/"):
            raise ValueError("invalid game API path")
        url = f"http://127.0.0.1:{self.game_api_port}{path}"
        if query:
            url += "?" + query
        data = None
        headers = {"Authorization": f"Bearer {self.api_token}"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            url, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
                status = response.status
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            status = exc.code
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            return 502, {
                "ok": False,
                "error": f"game API unavailable: {exc}",
            }
        try:
            decoded = json.loads(raw.decode("utf-8")) if raw else {"ok": True}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return 502, {"ok": False, "error": "invalid game API response"}
        if isinstance(decoded, dict):
            return status, decoded
        return status, {"ok": True, "result": decoded}

    def status(self) -> dict[str, Any]:
        processes = [self.processes[process_id].snapshot() for process_id in self.order]
        ports: dict[str, bool] = {}
        for process in processes:
            for port in process["ports"]:
                ports[str(port["port"])] = bool(port["listening"])
        healthy = bool(processes) and all(
            process["status"] == "running"
            and all(item["listening"] for item in process["ports"])
            for process in processes
        )
        return {
            "now": time.time(),
            "startedAt": self.started_at,
            "uptimeSeconds": round(time.time() - self.started_at, 1),
            "host": socket.gethostname(),
            "healthy": healthy,
            "processes": processes,
            "ports": ports,
            "links": {"site": self.site_url} if self.site_url else {},
            "system": self.metrics.snapshot(),
            "logs": {"lastSeq": self.logs.last_seq},
        }


def resolve_data_root(config_path: Path, data_root: Path | None) -> Path:
    if data_root is not None:
        return data_root
    return config_path.resolve().parent / "DataServer"


def tail_lines(path: Path, limit: int) -> list[str]:
    if limit <= 0 or not path.is_file():
        return []
    with path.open("rb") as file:
        file.seek(0, os.SEEK_END)
        size = file.tell()
        data = b""
        while size > 0 and data.count(b"\n") <= limit:
            step = min(8192, size)
            size -= step
            file.seek(size)
            data = file.read(step) + data
    return data.decode("utf-8", "replace").splitlines()[-limit:]


def read_audit_entries(path: Path, limit: int) -> list[dict[str, Any]]:
    entries = []
    for line in tail_lines(path, limit):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            entries.append(value)
    return entries


def build_process_specs(
    args: argparse.Namespace, api_token: str | None = None
) -> list[ProcessSpec]:
    config = Path(args.config)
    data_root = resolve_data_root(config, args.data_root)
    api_port = getattr(args, "api_port", None)
    if api_port is None:
        api_port = DEFAULT_API_PORT
    server_command = [
        args.python,
        "-m",
        "server",
        "--config",
        str(config),
        "--data-root",
        str(data_root),
        "--host",
        "127.0.0.1",
        "--port",
        str(args.game_port),
        "--ws-port",
        str(args.bridge_port),
        "--log-level",
        args.log_level,
    ]
    server_env: dict[str, str] = {}
    server_ports = [args.game_port, args.bridge_port]
    if api_port:
        token = api_token or secrets.token_urlsafe(24)
        server_command.extend(["--api-port", str(api_port)])
        server_env["PT_API_TOKEN"] = token
        server_ports.append(api_port)
    if args.name_list is not None:
        server_command.extend(["--name-list", str(args.name_list)])
    site_command = [args.python, str(SITE_SCRIPT), str(args.site_port), str(REPO_ROOT)]
    return [
        ProcessSpec(
            "server",
            "Servidor do jogo",
            tuple(server_command),
            REPO_ROOT,
            server_env,
            tuple(server_ports),
        ),
        ProcessSpec(
            "site",
            "Cliente web",
            tuple(site_command),
            REPO_ROOT,
            {"PT_GAME_PORTS": str(args.game_port)},
            (args.site_port,),
        ),
    ]


class MonitorHTTPServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], manager: MonitorManager) -> None:
        self.manager = manager
        super().__init__(server_address, MonitorHandler)


class MonitorHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _manager(self) -> MonitorManager:
        return cast(MonitorManager, getattr(self.server, "manager"))

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send_bytes(self, status: int, body: bytes, content_type: str, headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def _proxy_game(
        self, method: str, parsed: urllib.parse.SplitResult
    ) -> None:
        tail = parsed.path[len("/api/game"):]
        if tail in ("", "/"):
            self._json(
                200,
                {
                    "ok": True,
                    "gameApi": {
                        "port": self._manager().game_api_port,
                        "configured": bool(
                            self._manager().game_api_port
                            and self._manager().api_token
                        ),
                    },
                },
            )
            return
        if not tail.startswith("/") or tail.startswith("//"):
            self._json(404, {"ok": False, "error": "not found"})
            return
        suffix = "/api" + tail
        payload: dict[str, Any] | None = None
        if method in ("POST", "PUT"):
            payload = self._read_json(require_object=True)
            if payload is None:
                return
        try:
            status, result = self._manager().game_api_request(
                method, suffix, parsed.query, payload
            )
        except ValueError as exc:
            self._json(400, {"ok": False, "error": str(exc)})
            return
        self._json(status, result)

    def _serve_app_asset(self, name: str) -> None:
        content_types = {
            "index.html": "text/html; charset=utf-8",
            "app.js": "application/javascript; charset=utf-8",
            "styles.css": "text/css; charset=utf-8",
        }
        content_type = content_types.get(name)
        if content_type is None:
            self._json(404, {"ok": False, "error": "not found"})
            return
        try:
            data = (API_CLIENT_DIR / name).read_bytes()
        except OSError:
            self._json(404, {"ok": False, "error": "not found"})
            return
        headers = {
            "Content-Security-Policy": (
                "default-src 'self'; style-src 'self'; "
                "script-src 'self'; connect-src 'self'; "
                "img-src 'self' data:; frame-ancestors 'none'"
            ),
            "Cache-Control": "no-store",
        }
        self._send_bytes(200, data, content_type, headers)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        if path == "/app/favicon.ico":
            self._send_bytes(204, b"", "image/x-icon")
            return
        if path in ("/app", "/app/"):
            self._serve_app_asset("index.html")
            return
        if path.startswith("/app/"):
            self._serve_app_asset(path[len("/app/"):])
            return
        if path in ("/", "/index.html"):
            headers = {
                "Content-Security-Policy": (
                    "default-src 'self'; style-src 'unsafe-inline'; "
                    "script-src 'unsafe-inline'; connect-src 'self'; "
                    "img-src 'self' data:; frame-ancestors 'none'"
                )
            }
            self._send_bytes(200, MONITOR_HTML.encode("utf-8"), "text/html; charset=utf-8", headers)
            return
        if (path == "/favicon.ico"):
            self._send_bytes(204, b"", "image/x-icon")
            return
        if path.startswith("/api/game/") or path == "/api/game":
            self._proxy_game("GET", parsed)
            return
        if path == "/api/health":
            self._json(200, {"ok": True})
            return
        if path == "/api/status":
            self._json(200, self._manager().status())
            return
        if path == "/api/logs":
            query = urllib.parse.parse_qs(parsed.query)
            try:
                after = int(query.get("after", ["0"])[0])
                limit = int(query.get("limit", ["300"])[0])
            except ValueError:
                self._json(400, {"ok": False, "error": "invalid query"})
                return
            after = max(0, after)
            limit = max(1, min(limit, 1000))
            source = query.get("source", [None])[0] or None
            entries = self._manager().logs.query(after=after, limit=limit, source=source)
            self._json(200, {"ok": True, "entries": entries, "lastSeq": self._manager().logs.last_seq})
            return
        if path == "/api/audit":
            query = urllib.parse.parse_qs(parsed.query)
            name = query.get("name", ["drops"])[0]
            try:
                limit = int(query.get("limit", ["100"])[0])
            except ValueError:
                self._json(400, {"ok": False, "error": "invalid limit"})
                return
            try:
                audit = self._manager().audit(name, limit)
            except ValueError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            self._json(200, {"ok": True, **audit})
            return
        if path == "/api/world":
            try:
                world = self._manager().world_catalog()
            except (OSError, ValueError) as exc:
                self._json(500, {"ok": False, "error": str(exc)})
                return
            self._json(200, {"ok": True, **world})
            return
        self._json(404, {"ok": False, "error": "not found"})

    def do_HEAD(self) -> None:
        self.do_GET()

    def _read_json(self, *, require_object: bool) -> Any | None:
        origin = self.headers.get("Origin")
        if origin:
            host = self.headers.get("Host", "")
            if origin not in (f"http://{host}", f"https://{host}"):
                self._json(403, {"ok": False, "error": "origin not allowed"})
                return None
        content_type = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if content_type != "application/json":
            self._json(415, {"ok": False, "error": "application/json required"})
            return None
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > 65536:
            self._json(400, {"ok": False, "error": "invalid body"})
            return None
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(400, {"ok": False, "error": "invalid json"})
            return None
        if require_object and not isinstance(payload, dict):
            self._json(400, {"ok": False, "error": "invalid json object"})
            return None
        return payload

    def do_POST(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/api/game" or parsed.path.startswith("/api/game/"):
            self._proxy_game("POST", parsed)
            return
        if parsed.path == "/api/world":
            payload = self._read_json(require_object=False)
            if payload is None:
                return
            try:
                result = self._manager().save_world_catalog(payload)
            except ValueError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            except OSError:
                self._json(500, {"ok": False, "error": "internal error"})
                return
            self._json(200, {"ok": True, **result})
            return
        if parsed.path == "/api/admin":
            payload = self._read_json(require_object=True)
            if payload is None:
                return
            command = payload.get("command")
            if not isinstance(command, str) or not command.strip():
                self._json(400, {"ok": False, "error": "missing command"})
                return
            manager = self._manager()
            # Descobre a porta do jogo a partir do spec "server"
            game_port = None
            server_spec = manager.specs.get("server")
            if server_spec and server_spec.ports:
                game_port = server_spec.ports[0]
            if game_port is None:
                game_port = DEFAULT_GAME_PORT
            result = manager.send_admin_command(game_port, command.strip())
            status = 200 if result.get("ok") else 502
            self._json(status, result)
            return
        if parsed.path != "/api/action":
            self._json(404, {"ok": False, "error": "not found"})
            return
        payload = self._read_json(require_object=True)
        if payload is None:
            return
        action = payload.get("action")
        target = payload.get("target")
        if not isinstance(action, str):
            self._json(400, {"ok": False, "error": "missing action"})
            return
        if target is not None and not isinstance(target, str):
            self._json(400, {"ok": False, "error": "invalid target"})
            return
        try:
            result = self._manager().action(action, target)
        except ValueError as exc:
            self._json(400, {"ok": False, "error": str(exc)})
            return
        except Exception:
            self._json(500, {"ok": False, "error": "internal error"})
            return
        self._json(200 if result.get("ok") else 500, result)

    def do_PUT(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path.startswith("/api/game/"):
            self._proxy_game("PUT", parsed)
            return
        self._json(405, {"ok": False, "error": "method not allowed"})

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path.startswith("/api/game/"):
            self._proxy_game("DELETE", parsed)
            return
        self._json(405, {"ok": False, "error": "method not allowed"})

    def do_OPTIONS(self) -> None:
        self._json(405, {"ok": False, "error": "method not allowed"})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="start.py",
        description="Inicia servidor, cliente web e painel de monitoramento",
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help="host do painel (padrao: 127.0.0.1)")
    parser.add_argument("--monitor-port", type=int, default=DEFAULT_MONITOR_PORT)
    parser.add_argument("--site-port", type=int, default=DEFAULT_SITE_PORT)
    parser.add_argument("--game-port", type=int, default=DEFAULT_GAME_PORT)
    parser.add_argument("--bridge-port", type=int, default=DEFAULT_BRIDGE_PORT)
    parser.add_argument(
        "--api-port",
        type=int,
        default=DEFAULT_API_PORT,
        help=(
            "porta da API HTTP local do servidor do jogo "
            f"(padrao: {DEFAULT_API_PORT}; 0 desativa)"
        ),
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--data-root", type=Path, default=None)
    parser.add_argument("--name-list", type=Path, default=None)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"], default="INFO")
    parser.add_argument("--max-log-lines", type=int, default=4000)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--admin-client",
        type=Path,
        default=None,
        help="caminho para admin_client.json (conta/senha/personagem admin para o painel administrar o servidor do jogo)",
    )
    return parser


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    return build_parser().parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    for name, port in (
        ("game-port", args.game_port),
        ("bridge-port", args.bridge_port),
        ("site-port", args.site_port),
    ):
        if not 1 <= port <= 65535:
            parser.error(f"--{name} precisa estar entre 1 e 65535")
    if not 0 <= args.api_port <= 65535:
        parser.error("--api-port precisa estar entre 0 e 65535")
    if not 0 <= args.monitor_port <= 65535:
        parser.error("--monitor-port precisa estar entre 0 e 65535")
    if args.max_log_lines < 1:
        parser.error("--max-log-lines precisa ser >= 1")
    checked_ports = [
        args.game_port,
        args.bridge_port,
        args.site_port,
    ]
    if args.api_port:
        checked_ports.append(args.api_port)
    conflicts = port_conflicts("127.0.0.1", checked_ports)
    if args.monitor_port and not is_port_free(args.host, args.monitor_port):
        conflicts.append(args.monitor_port)
    conflicts = sorted(set(conflicts))
    if conflicts:
        print("Porta(s) em uso: " + ", ".join(str(port) for port in conflicts), file=sys.stderr)
        print("Use --game-port, --bridge-port, --api-port, --site-port ou --monitor-port para escolher outras.", file=sys.stderr)
        return 1
    logs = LogBuffer(args.max_log_lines)
    api_token = secrets.token_urlsafe(24) if args.api_port else None
    specs = build_process_specs(args, api_token=api_token)
    site_url = f"http://127.0.0.1:{args.site_port}/"
    data_root = resolve_data_root(args.config, args.data_root)
    admin_credentials = load_admin_credentials(env=os.environ, file_path=args.admin_client, data_root=data_root)
    if admin_credentials is None:
        print(
            "Aviso: painel admin sem credenciais; crie "
            f"{data_root / 'admin_client.json'} ou defina PT_ADMIN_USER/PT_ADMIN_PASSWORD/PT_ADMIN_CHARACTER",
        )
    manager = MonitorManager(
        specs,
        logs,
        site_url=site_url,
        world_path=data_root / "world.json",
        admin_credentials=admin_credentials,
        audit_paths={
            "drops": data_root / "drop_audit.jsonl",
            "recovery": data_root / "item_recovery.jsonl",
            "movement": data_root / "movement_audit.jsonl",
            "rates": data_root / "rate_audit.jsonl",
        },
        game_api_port=args.api_port or None,
        api_token=api_token,
    )
    try:
        httpd = MonitorHTTPServer((args.host, args.monitor_port), manager)
    except OSError as exc:
        print(f"Nao foi possivel abrir o painel em {args.host}:{args.monitor_port}: {exc}", file=sys.stderr)
        return 1
    actual_port = httpd.server_address[1]
    monitor_url = f"http://{args.host}:{actual_port}/"
    results = manager.start_all()
    failed = [name for name, result in results.items() if not result.get("ok")]
    print(f"Servidor do jogo: 127.0.0.1:{args.game_port} (bridge 127.0.0.1:{args.bridge_port})")
    if args.api_port:
        print(f"API local do jogo: http://127.0.0.1:{args.api_port}/api/ (via painel: /api/game/)")
    print(f"Cliente web: {site_url}")
    print(f"Painel de monitoramento: {monitor_url}")
    if failed:
        print("Falha ao iniciar: " + ", ".join(failed) + "; veja os logs no painel.", file=sys.stderr)
    if not args.no_browser:
        try:
            threading.Timer(0.4, webbrowser.open, args=(monitor_url,)).start()
        except Exception:
            pass
    previous_term = signal.getsignal(signal.SIGTERM)

    def stop_signal(signum: int, frame: Any) -> None:
        raise KeyboardInterrupt

    try:
        signal.signal(signal.SIGTERM, stop_signal)
    except (ValueError, OSError):
        pass
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            signal.signal(signal.SIGTERM, previous_term)
        except (ValueError, OSError):
            pass
        httpd.server_close()
        manager.stop_all()
        print("Servidor, site e painel encerrados.")
    return 0
