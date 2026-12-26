import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.passwords import (  # noqa: E402
    PASSWORD_DIR_NAME,
    OfflinePasswordStore,
    is_valid_password_id,
    offline_password_hash,
)


class OfflinePasswordHashTests(unittest.TestCase):
    def test_known_vectors(self):
        self.assertEqual(offline_password_hash("player", "secret"), "8881CF923F7CDE7C")
        self.assertEqual(offline_password_hash("player", "Secret"), "25F07B628BF8A4EB")
        self.assertEqual(offline_password_hash("", ""), "E06259DB2FBE46BD")
        self.assertEqual(offline_password_hash("abc", ""), "115CB0DE83BA92F6")

    def test_user_id_is_lowercased_password_is_case_sensitive(self):
        self.assertEqual(
            offline_password_hash("Player", "secret"),
            offline_password_hash("player", "secret"),
        )
        self.assertNotEqual(
            offline_password_hash("player", "Secret"),
            offline_password_hash("player", "secret"),
        )

    def test_bytes_and_unicode_inputs(self):
        self.assertEqual(
            offline_password_hash(b"player", b"secret"),
            offline_password_hash("player", "secret"),
        )
        unicode_hash = offline_password_hash("usuário", "sënhã")
        self.assertEqual(len(unicode_hash), 16)
        self.assertRegex(unicode_hash, r"^[0-9A-F]{16}$")


class OfflinePasswordIdTests(unittest.TestCase):
    def test_valid_ids(self):
        self.assertTrue(is_valid_password_id("player"))
        self.assertTrue(is_valid_password_id("user name"))
        self.assertTrue(is_valid_password_id("usuário_1"))

    def test_invalid_ids(self):
        self.assertFalse(is_valid_password_id(""))
        for char in '\\/:*?"<>|.':
            with self.subTest(char=char):
                self.assertFalse(is_valid_password_id(f"user{char}name"))


class OfflinePasswordStoreTests(unittest.TestCase):
    def test_file_path_and_first_login_creates_password(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = OfflinePasswordStore(tmp)
            self.assertEqual(store.password_dir, Path(tmp) / PASSWORD_DIR_NAME)
            self.assertEqual(store.file_path("player"), Path(tmp) / "password" / "player.pw")
            self.assertTrue(store.verify_or_set("player", "secret"))
            self.assertEqual(
                store.file_path("player").read_bytes(),
                b"8881CF923F7CDE7C",
            )

    def test_later_logins_compare_stored_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = OfflinePasswordStore(tmp)
            self.assertTrue(store.verify_or_set("player", "secret"))
            self.assertTrue(store.verify_or_set("player", "secret"))
            self.assertFalse(store.verify_or_set("player", "wrong"))
            self.assertFalse(store.verify_or_set("player", ""))
            self.assertTrue(store.verify_or_set("Player", "secret"))
            self.assertEqual(
                store.file_path("Player").read_bytes(), b"8881CF923F7CDE7C"
            )

    def test_invalid_id_does_not_touch_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = OfflinePasswordStore(tmp)
            self.assertFalse(store.verify_or_set("", "secret"))
            self.assertFalse(store.verify_or_set("a/b", "secret"))
            self.assertFalse((Path(tmp) / PASSWORD_DIR_NAME).exists())

    def test_stored_file_with_trailing_nul_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = OfflinePasswordStore(tmp)
            store.password_dir.mkdir(parents=True)
            store.file_path("player").write_bytes(b"8881CF923F7CDE7C\x00garbage")
            self.assertTrue(store.verify_or_set("player", "secret"))
            store.file_path("player").write_bytes(b"DEADBEEF")
            self.assertFalse(store.verify_or_set("player", "secret"))

    def test_created_password_file_is_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = OfflinePasswordStore(tmp)
            self.assertTrue(store.verify_or_set("player", "secret"))
            mode = store.file_path("player").stat().st_mode & 0o777
            self.assertEqual(mode, 0o600)

    def test_creation_race_uses_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = OfflinePasswordStore(tmp)
            store.password_dir.mkdir(parents=True)
            store.file_path("player").write_bytes(b"8881CF923F7CDE7C")
            with mock.patch.object(
                Path,
                "read_bytes",
                side_effect=[FileNotFoundError, b"8881CF923F7CDE7C"],
            ):
                self.assertTrue(store.verify_or_set("player", "secret"))
            with mock.patch.object(
                Path,
                "read_bytes",
                side_effect=[FileNotFoundError, b"DEADBEEF"],
            ):
                self.assertFalse(store.verify_or_set("player", "secret"))

    def test_read_error_returns_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = OfflinePasswordStore(tmp)
            store.password_dir.mkdir(parents=True)
            store.file_path("player").write_bytes(b"8881CF923F7CDE7C")
            with mock.patch.object(Path, "read_bytes", side_effect=PermissionError):
                self.assertFalse(store.verify_or_set("player", "secret"))


if __name__ == "__main__":
    unittest.main()
