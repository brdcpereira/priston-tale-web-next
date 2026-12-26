"""Tests for the monitor's admin client (server/admin_client.py).

The integration tests boot a real game server on an ephemeral port and talk
to it through the same handshake the game client performs.
"""

import asyncio
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.admin_client import (  # noqa: E402
    AdminClientError,
    AdminCredentials,
    load_admin_credentials,
    run_admin_command,
)
from server import protocol as p  # noqa: E402
from server.config import ServerConfig  # noqa: E402
from server.storage import GameStorage  # noqa: E402
from server.app import PristonServer  # noqa: E402
from server import monitor as monitor_module  # noqa: E402


class CredentialLoadingTests(unittest.TestCase):
    def test_loads_from_env(self):
        env = {
            "PT_ADMIN_USER": "gm",
            "PT_ADMIN_PASSWORD": "pw",
            "PT_ADMIN_CHARACTER": "GMHero",
        }
        credentials = load_admin_credentials(env=env)
        self.assertEqual(credentials, AdminCredentials("gm", "pw", "GMHero"))

    def test_loads_from_json_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "admin_client.json"
            path.write_text(
                json.dumps(
                    {"account": "gm", "password": "pw", "character": "GMHero"}
                ),
                encoding="utf-8",
            )
            credentials = load_admin_credentials(env={}, file_path=path)
            self.assertEqual(credentials, AdminCredentials("gm", "pw", "GMHero"))

    def test_env_wins_over_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "admin_client.json"
            path.write_text(
                json.dumps(
                    {"account": "file", "password": "pw", "character": "FileHero"}
                ),
                encoding="utf-8",
            )
            env = {
                "PT_ADMIN_USER": "env",
                "PT_ADMIN_PASSWORD": "pw",
                "PT_ADMIN_CHARACTER": "EnvHero",
                "PT_ADMIN_CLIENT": str(path),
            }
            credentials = load_admin_credentials(env=env)
            self.assertEqual(credentials.account, "env")

    def test_returns_none_when_unconfigured(self):
        self.assertIsNone(load_admin_credentials(env={}, data_root=None))

    def test_pack_player_info_roundtrip(self):
        packet = p.pack_player_info(
            name="GMHero", serial=0x12345678, x=1, y=2, z=3, level=50
        )
        info = p.parse_player_info(packet)
        self.assertEqual(info.name, "GMHero")
        self.assertEqual(info.object_serial, 0x12345678)
        self.assertEqual((info.x, info.y, info.z), (1, 2, 3))
        self.assertEqual(info.level, 50)


class AdminClientIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "admins.json").write_text(
            json.dumps(
                {
                    "admins": [
                        {
                            "account": "gm",
                            "character": "GMHero",
                            "ip": "127.0.0.1",
                            "level": 5,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        self.storage = GameStorage(self.root)
        self.storage.ensure_account("gm")
        self.storage.create_character("gm", "GMHero")
        self.storage.save_record(
            "GMHero", p.build_record(name="GMHero", level=50)
        )
        self.config = ServerConfig()
        self.config.offline_mode = True
        self.config.offline_passwords = True
        self.server = PristonServer(
            config=self.config,
            storage=self.storage,
            host="127.0.0.1",
            port=0,
        )
        await self.server.start()
        self.port = self.server.port
        self.credentials = AdminCredentials("gm", "pw", "GMHero")

    async def asyncTearDown(self):
        await self.server.close()
        self._tmp.cleanup()

    async def test_chat_command_roundtrip(self):
        result = await asyncio.to_thread(
            run_admin_command,
            "127.0.0.1",
            self.port,
            "/time",
            self.credentials,
            timeout=3.0,
            settle=0.4,
        )
        self.assertTrue(result["ok"])
        self.assertTrue(any("Server time:" in line for line in result["lines"]))

    async def test_admin_only_command(self):
        result = await asyncio.to_thread(
            run_admin_command,
            "127.0.0.1",
            self.port,
            "admin who",
            self.credentials,
            timeout=3.0,
            settle=0.4,
        )
        self.assertTrue(result["ok"])
        self.assertTrue(
            any("Players:" in line for line in result["lines"]),
            result,
        )

    async def test_admin_spawn_reaches_world(self):
        result = await asyncio.to_thread(
            run_admin_command,
            "127.0.0.1",
            self.port,
            "/monster Wild Buma 1 100 200 300",
            self.credentials,
            timeout=3.0,
            settle=0.4,
        )
        self.assertTrue(result["ok"])
        self.assertTrue(
            any("Spawned 1x" in line for line in result["lines"]),
            result,
        )
        spawned = [
            npc
            for npc in self.server.world_hub.npc_world.snapshot()
            if npc.definition.name == "Wild Buma" and npc.position[0] == 100
        ]
        self.assertEqual(len(spawned), 1)

    async def test_wrong_password_is_rejected(self):
        # First command sets the password (offline password store).
        await asyncio.to_thread(
            run_admin_command,
            "127.0.0.1",
            self.port,
            "/time",
            self.credentials,
            timeout=3.0,
            settle=0.2,
        )
        bad = AdminCredentials("gm", "WRONG", "GMHero")
        with self.assertRaises(AdminClientError):
            await asyncio.to_thread(
                run_admin_command,
                "127.0.0.1",
                self.port,
                "/time",
                bad,
                timeout=3.0,
                settle=0.2,
            )

    async def test_unconfigured_monitor_reports_error(self):
        manager = monitor_module.MonitorManager([])
        result = manager.send_admin_command(self.port, "/time")
        self.assertFalse(result["ok"])
        self.assertIn("admin_client.json", result["error"])


if __name__ == "__main__":
    unittest.main()



class AdminApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.manager = monitor_module.MonitorManager([])
        self.httpd = monitor_module.MonitorHTTPServer(("127.0.0.1", 0), self.manager)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(
            target=self.httpd.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        self._tmp.cleanup()

    def post_admin(self, payload):
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/admin",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_api_admin_unconfigured(self):
        status, body = self.post_admin({"command": "/time"})
        self.assertEqual(status, 502)
        self.assertFalse(body["ok"])
        self.assertIn("admin_client.json", body["error"])

    def test_api_admin_success(self):
        self.manager.admin_credentials = AdminCredentials("gm", "pw", "GMHero")
        with unittest.mock.patch.object(
            monitor_module,
            "run_admin_command",
            return_value={"ok": True, "lines": ["Server time: 10:00:00"]},
        ) as fake:
            status, body = self.post_admin({"command": "/time"})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        self.assertIn("Server time:", body["response"])
        fake.assert_called_once()

    def test_api_admin_failure(self):
        self.manager.admin_credentials = AdminCredentials("gm", "pw", "GMHero")
        with unittest.mock.patch.object(
            monitor_module,
            "run_admin_command",
            return_value={"ok": False, "error": "login rejected: check the admin account credentials"},
        ):
            status, body = self.post_admin({"command": "/time"})
        self.assertEqual(status, 502)
        self.assertFalse(body["ok"])
        self.assertIn("login rejected", body["error"])

    def test_api_admin_validation(self):
        status, body = self.post_admin({"command": "   "})
        self.assertEqual(status, 400)
        self.assertFalse(body["ok"])
