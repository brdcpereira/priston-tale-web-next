import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p  # noqa: E402
from server.storage import (  # noqa: E402
    ACCOUNT_HEADER,
    ACCOUNT_SIZE,
    AccountData,
    GameStorage,
    is_reserved_filename,
    is_safe_account_id,
    reserved_filename,
    user_code,
    validate_character_name,
)


def make_record(
    name,
    *,
    size=16384,
    level=10,
    brood=3,
    money=100,
    save_time=0,
):
    return p.build_record(
        size=size,
        name=name,
        model_name="model",
        model_name2="model2",
        job_code=2,
        level=level,
        brood=brood,
        start_field=4,
        pos_x=50,
        pos_z=-60,
        money=money,
        save_time=save_time,
    )


class StorageHelperTests(unittest.TestCase):
    def test_user_code(self):
        self.assertEqual(user_code(""), 0)
        self.assertEqual(user_code("a"), 65)
        self.assertEqual(user_code("A"), 65)
        self.assertEqual(user_code("Ab"), 131)
        self.assertEqual(user_code("AB"), 131)
        self.assertEqual(user_code(b"Ab"), 131)
        self.assertEqual(user_code(b"\xff"), 255)
        self.assertEqual(user_code("z" * 4), (90 * 4) & 0xFF)
        self.assertEqual(user_code("Ā"), (196 + 128) & 0xFF)

    def test_reserved_filename(self):
        for name in ("prn", "PRN", "con", "CoN", "com0", "COM9", "lpt0", "LPT9"):
            with self.subTest(name=name):
                self.assertTrue(is_reserved_filename(name))
                self.assertEqual(reserved_filename(name), "\uff03" + name)
        for name in ("", "pr", "prnx", "conx", "com", "com10", "lpt", "lptx", "aux"):
            with self.subTest(name=name):
                self.assertFalse(is_reserved_filename(name))
                self.assertEqual(reserved_filename(name), name)

    def test_safe_account_id(self):
        self.assertTrue(is_safe_account_id("player"))
        self.assertTrue(is_safe_account_id("a" * 31))
        self.assertFalse(is_safe_account_id("a" * 32))
        self.assertFalse(is_safe_account_id(""))
        for bad in ("a/b", "a\\b", "a\x00b"):
            with self.subTest(bad=bad):
                self.assertFalse(is_safe_account_id(bad))
        self.assertFalse(is_safe_account_id("é" * 16))
        self.assertTrue(is_safe_account_id("user name.1"))

    def test_validate_character_name(self):
        self.assertTrue(validate_character_name("Hero"))
        self.assertTrue(validate_character_name("a" * 17))
        self.assertTrue(validate_character_name("Hero One"))
        self.assertFalse(validate_character_name(""))
        self.assertFalse(validate_character_name("a" * 18))
        self.assertFalse(validate_character_name("é" * 9))
        for bad in (".", "..", "a/b", "a\\b", "a\x00b", "a\x1fb", "\n"):
            with self.subTest(bad=bad):
                self.assertFalse(validate_character_name(bad))


class AccountDataTests(unittest.TestCase):
    def test_roundtrip(self):
        account = AccountData("PS_TAILID 1.10", "player", ["Hero", "", "Alt"])
        raw = account.to_bytes()
        self.assertEqual(len(raw), ACCOUNT_SIZE)
        self.assertEqual(raw[:16].rstrip(b"\x00"), ACCOUNT_HEADER)
        parsed = AccountData.from_bytes(raw)
        self.assertEqual(parsed.header, account.header)
        self.assertEqual(parsed.user_id, "player")
        self.assertEqual(parsed.characters, ["Hero", "", "Alt", "", "", ""])

    def test_limits_and_padding(self):
        account = AccountData("H", "id", [f"c{i}" for i in range(10)])
        parsed = AccountData.from_bytes(account.to_bytes())
        self.assertEqual(parsed.characters, [f"c{i}" for i in range(6)])
        short = AccountData.from_bytes(b"")
        self.assertEqual(short.header, "")
        self.assertEqual(short.characters, [""] * 6)
        truncated = AccountData.from_bytes(account.to_bytes()[:25])
        self.assertEqual(truncated.header, "H")
        self.assertEqual(truncated.user_id, "id")
        long_name = AccountData("H", "u", ["x" * 40])
        self.assertEqual(
            AccountData.from_bytes(long_name.to_bytes()).characters[0],
            "x" * 31,
        )


class GameStorageTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.storage = GameStorage(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def test_paths(self):
        self.assertEqual(
            self.storage.account_path("player"),
            self.root / "userinfo" / str(user_code("player")) / "player.dat",
        )
        self.assertEqual(
            self.storage.record_path("Hero"),
            self.root / "userdata" / str(user_code("Hero")) / "Hero.dat",
        )
        self.assertEqual(
            self.storage.backup_path("Hero"),
            self.root / "userdata_backup" / str(user_code("Hero")) / "Hero.dat",
        )
        self.assertEqual(
            self.storage.deleted_path("Hero"),
            self.root / "deleted" / "Hero.dat",
        )
        self.assertEqual(
            self.storage.account_path("con"),
            self.root / "userinfo" / str(user_code("con")) / "\uff03con.dat",
        )

    def test_atomic_write_cleans_temp(self):
        target = self.root / "sub" / "file.dat"
        GameStorage._atomic_write(target, b"abc")
        self.assertEqual(target.read_bytes(), b"abc")
        self.assertEqual(list(target.parent.iterdir()), [target])
        with mock.patch.object(Path, "write_bytes", side_effect=OSError):
            with self.assertRaises(OSError):
                GameStorage._atomic_write(target, b"x")
        self.assertEqual(target.read_bytes(), b"abc")

    def test_ensure_account_creates_and_loads(self):
        account = self.storage.ensure_account("player")
        self.assertEqual(account.header, "PS_TAILID 1.10")
        self.assertEqual(account.user_id, "player")
        self.assertEqual(account.characters, [""] * 6)
        path = self.storage.account_path("player")
        self.assertEqual(path.read_bytes(), account.to_bytes())
        again = self.storage.ensure_account("player")
        self.assertEqual(again, account)
        upper = self.storage.ensure_account("PLAYER")
        self.assertEqual(upper.user_id, "PLAYER")
        self.assertTrue(self.storage.account_path("PLAYER").exists())
        self.assertTrue(self.storage.account_path("player").exists())

    def test_ensure_account_backs_up_invalid_file(self):
        path = self.storage.account_path("player")
        path.parent.mkdir(parents=True)
        other = AccountData("X", "someone", ["Hero"])
        path.write_bytes(other.to_bytes())
        account = self.storage.ensure_account("player")
        self.assertEqual(account.user_id, "player")
        self.assertEqual(
            path.with_name(path.name + ".bad").read_bytes(), other.to_bytes()
        )
        path.write_bytes(b"garbage")
        account = self.storage.ensure_account("player")
        self.assertEqual(account.user_id, "player")
        self.assertEqual(
            path.with_name(path.name + ".bad").read_bytes(), b"garbage"
        )

    def test_ensure_account_rejects_unsafe_id(self):
        for bad in ("", "a/b", "a" * 32):
            with self.assertRaises(ValueError):
                self.storage.ensure_account(bad)

    def test_check_name_allowed(self):
        self.assertTrue(self.storage.check_name_allowed("Hero"))
        names = self.root / "names"
        names.mkdir()
        storage = GameStorage(self.root, character_name_list_dir=names)
        self.assertTrue(storage.check_name_allowed("Hero"))
        (names / f"{user_code('Hero')}.txt").write_bytes(b"")
        self.assertFalse(storage.check_name_allowed("Hero"))
        entry = b"Other.dat".ljust(48, b"\x00")
        (names / f"{user_code('Hero')}.txt").write_bytes(entry)
        self.assertTrue(storage.check_name_allowed("Hero"))
        target = b"Hero.dat".ljust(48, b"\x00")
        (names / f"{user_code('Hero')}.txt").write_bytes(entry + target + b"short")
        self.assertFalse(storage.check_name_allowed("Hero"))
        (names / f"{user_code('con')}.txt").write_bytes(
            "\uff03con.dat".encode("utf-8").ljust(48, b"\x00")
        )
        self.assertFalse(storage.check_name_allowed("con"))

    def test_is_data(self):
        self.assertTrue(self.storage.is_data(""))
        self.assertTrue(self.storage.is_data("a/b"))
        self.assertFalse(self.storage.is_data("Hero"))
        self.storage.record_path("Hero").parent.mkdir(parents=True)
        self.storage.record_path("Hero").write_bytes(b"\x00")
        self.assertTrue(self.storage.is_data("Hero"))
        names = self.root / "names"
        names.mkdir()
        storage = GameStorage(self.root, character_name_list_dir=names)
        (names / f"{user_code('Blocked')}.txt").write_bytes(
            b"Blocked.dat".ljust(48, b"\x00")
        )
        self.assertTrue(storage.is_data("Blocked"))
        self.assertFalse(storage.is_data("Other"))
        self.assertTrue(storage.is_data("Hero"))

    def test_account_character_name(self):
        self.assertIsNone(self.storage.account_character_name("player", "Hero"))
        self.storage.ensure_account("player")
        self.assertIsNone(self.storage.account_character_name("player", "Hero"))
        self.assertTrue(self.storage.create_character("player", "Hero"))
        self.assertEqual(
            self.storage.account_character_name("player", "hero"), "Hero"
        )
        self.assertIsNone(self.storage.account_character_name("player", "Alt"))

    def test_create_character_slots_and_limits(self):
        self.assertFalse(self.storage.create_character("player", "Hero"))
        self.storage.ensure_account("player")
        self.assertFalse(self.storage.create_character("player", "bad/name"))
        self.assertFalse(self.storage.create_character("player", ""))
        for index in range(6):
            self.assertTrue(self.storage.create_character("player", f"Hero{index}"))
            placeholder = self.storage.record_path(f"Hero{index}").read_bytes()
            self.assertEqual(placeholder, b"\x00" * p.SR_RECORD_MEMORY_SIZE)
        self.assertFalse(self.storage.create_character("player", "HeroExtra"))
        self.assertFalse(self.storage.create_character("player", "hero0"))
        account = AccountData.from_bytes(
            self.storage.account_path("player").read_bytes()
        )
        self.assertEqual(account.characters, [f"Hero{i}" for i in range(6)])
        self.storage.record_path("Hero0").write_bytes(make_record("Hero0"))
        self.storage.delete_character("player", "Hero1")
        self.assertTrue(self.storage.create_character("player", "NewHero"))
        account = AccountData.from_bytes(
            self.storage.account_path("player").read_bytes()
        )
        self.assertEqual(account.characters[1], "NewHero")

    def test_create_character_respects_name_list(self):
        names = self.root / "names"
        names.mkdir()
        storage = GameStorage(self.root, character_name_list_dir=names)
        storage.ensure_account("player")
        (names / f"{user_code('Blocked')}.txt").write_bytes(
            b"Blocked.dat".ljust(48, b"\x00")
        )
        self.assertFalse(storage.create_character("player", "Blocked"))
        self.assertTrue(storage.create_character("player", "Allowed"))

    def test_list_characters_empty_and_placeholder_cleanup(self):
        self.assertEqual(self.storage.list_characters("player"), [])
        self.assertTrue(self.storage.create_character("player", "Hero"))
        self.assertEqual(self.storage.list_characters("player"), [])
        account = AccountData.from_bytes(
            self.storage.account_path("player").read_bytes()
        )
        self.assertEqual(account.characters[0], "")
        # The never-saved placeholder file is removed with the account slot,
        # so the same name can be created again (legacy WebCheckCharFile).
        self.assertFalse(self.storage.record_path("Hero").exists())
        self.assertTrue(self.storage.create_character("player", "Hero"))

    def test_list_characters_returns_summaries(self):
        self.storage.ensure_account("player")
        self.storage.create_character("player", "Hero")
        self.storage.create_character("player", "Alt")
        hero = make_record("Hero", level=25, brood=7, size=16384)
        alt = make_record("Alt", level=3, brood=1, size=20000)
        self.assertTrue(self.storage.save_record("Hero", hero))
        self.assertTrue(self.storage.save_record("Alt", alt))
        result = self.storage.list_characters("player")
        self.assertEqual([c.name for c in result], ["Hero", "Alt"])
        self.assertEqual(result[0].level, 25)
        self.assertEqual(result[0].brood, 7)
        self.assertEqual(result[0].pos_x, 50)
        self.assertEqual(result[0].pos_z, -60)
        self.assertEqual(result[1].job_code, 2)
        self.assertEqual(result[1].start_field, 4)
        self.assertEqual(result[1].armor_code, 0)

    def test_list_characters_restores_backup_exact_bytes(self):
        self.storage.ensure_account("player")
        self.storage.create_character("player", "Hero")
        original = make_record("Hero", level=30, size=18000)
        self.assertTrue(self.storage.save_record("Hero", original))
        newer = make_record("Hero", level=31, size=17000)
        self.assertTrue(self.storage.save_record("Hero", newer))
        backup = self.storage.backup_path("Hero")
        self.assertEqual(backup.read_bytes(), original)
        self.storage.record_path("Hero").write_bytes(b"garbage")
        results = self.storage.list_characters("player")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].level, 30)
        self.assertEqual(self.storage.record_path("Hero").read_bytes(), original)

    def test_list_characters_backup_missing_and_bad_records(self):
        self.storage.ensure_account("player")
        self.assertTrue(self.storage.create_character("player", "Missing"))
        self.storage.record_path("Missing").unlink()
        self.assertTrue(self.storage.create_character("player", "Bad"))
        self.storage.record_path("Bad").write_bytes(b"not a record")
        self.assertTrue(self.storage.create_character("player", "NoBackup"))
        self.storage.record_path("NoBackup").unlink()
        self.assertEqual(self.storage.list_characters("player"), [])
        account = AccountData.from_bytes(
            self.storage.account_path("player").read_bytes()
        )
        self.assertEqual(account.characters[0], "")
        self.assertEqual(account.characters[1], "Bad")
        self.assertEqual(account.characters[2], "")

        self.storage.ensure_account("player")
        self.storage.create_character("player", "OnlyBackup")
        self.storage.record_path("OnlyBackup").write_bytes(b"")
        self.storage.backup_path("OnlyBackup").parent.mkdir(parents=True)
        self.storage.backup_path("OnlyBackup").write_bytes(
            make_record("OnlyBackup", level=44, size=19000)
        )
        results = self.storage.list_characters("player")
        self.assertEqual([(c.name, c.level) for c in results], [("OnlyBackup", 44)])
        self.assertEqual(
            self.storage.record_path("OnlyBackup").read_bytes(),
            self.storage.backup_path("OnlyBackup").read_bytes(),
        )

    def test_delete_character_basic_and_case_insensitive(self):
        self.assertFalse(self.storage.delete_character("player", "Hero"))
        self.storage.ensure_account("player")
        self.assertTrue(self.storage.delete_character("player", "Nobody"))
        self.storage.create_character("player", "Hero")
        self.storage.save_record("Hero", make_record("Hero", level=5))
        self.assertTrue(self.storage.delete_character("player", "hero"))
        self.assertFalse(self.storage.record_path("Hero").exists())
        self.assertFalse(self.storage.deleted_path("Hero").exists())
        account = AccountData.from_bytes(
            self.storage.account_path("player").read_bytes()
        )
        self.assertEqual(account.characters, [""] * 6)
        self.assertTrue(self.storage.delete_character("player", "Hero"))

    def test_delete_character_deleted_archive_levels(self):
        self.storage.ensure_account("player")
        for name, level in (("Ten", 10), ("Nineteen", 19)):
            self.storage.create_character("player", name)
            self.storage.save_record(name, make_record(name, level=level))
            self.storage.deleted_path(name).parent.mkdir(parents=True, exist_ok=True)
            self.storage.deleted_path(name).write_bytes(b"old")
            self.assertTrue(self.storage.delete_character("player", name))
            self.assertEqual(
                self.storage.deleted_path(name).read_bytes(),
                make_record(name, level=level),
            )

        for name, level in (("Twenty", 20), ("High", 50)):
            self.storage.create_character("player", name)
            record = make_record(name, level=level)
            self.storage.save_record(name, record)
            self.storage.deleted_path(name).write_bytes(b"keep")
            self.assertTrue(self.storage.delete_character("player", name))
            self.assertEqual(self.storage.deleted_path(name).read_bytes(), b"keep")

        self.storage.create_character("player", "Fresh")
        fresh = make_record("Fresh", level=20)
        self.storage.save_record("Fresh", fresh)
        self.assertTrue(self.storage.delete_character("player", "Fresh"))
        self.assertEqual(self.storage.deleted_path("Fresh").read_bytes(), fresh)

    def test_delete_character_missing_record_and_padded_level(self):
        self.storage.ensure_account("player")
        self.storage.create_character("player", "Gone")
        self.storage.record_path("Gone").unlink()
        self.assertTrue(self.storage.delete_character("player", "Gone"))

        self.storage.create_character("player", "Long")
        raw = make_record("Long", level=30, size=17000)
        self.storage.record_path("Long").write_bytes(raw)
        self.assertTrue(self.storage.delete_character("player", "Long"))
        self.assertEqual(self.storage.deleted_path("Long").read_bytes(), raw)

    def test_load_character_record(self):
        self.storage.ensure_account("player")
        self.assertIsNone(self.storage.load_character_record("player", "Hero"))
        self.storage.create_character("player", "Hero")
        self.assertIsNone(self.storage.load_character_record("player", "Hero"))
        record = make_record("Hero", size=17000)
        self.storage.save_record("Hero", record)
        loaded = self.storage.load_character_record("player", "hero")
        assert loaded is not None
        self.assertEqual(loaded[: len(record)], record)
        self.assertEqual(len(loaded), p.TRANS_RECORD_DATA_SIZE)

        def assert_invalid(data):
            self.storage.record_path("Hero").write_bytes(data)
            self.assertIsNone(self.storage.load_character_record("player", "Hero"))

        assert_invalid(b"\x00" * p.SR_RECORD_MEMORY_SIZE)
        bad_code = bytearray(make_record("Hero", size=16384))
        struct.pack_into("<i", bad_code, 4, 999)
        assert_invalid(bytes(bad_code))
        bad_size = bytearray(make_record("Hero", size=16384))
        struct.pack_into("<i", bad_size, 0, 0)
        assert_invalid(bytes(bad_size))
        bad_size2 = bytearray(make_record("Hero", size=16384))
        struct.pack_into("<i", bad_size2, 0, p.TRANS_RECORD_DATA_SIZE + 1)
        assert_invalid(bytes(bad_size2))

    def test_unsafe_account_entries_are_not_touched(self):
        self.storage.ensure_account("player")
        outside = self.storage.userdata_dir / "evil.dat"
        outside.parent.mkdir(parents=True, exist_ok=True)
        outside.write_bytes(make_record("evil", size=500))
        account = self.storage._read_account_file(
            self.storage.account_path("player")
        )
        assert account is not None
        account.characters[0] = "../evil"
        self.storage._write_account("player", account)
        self.assertEqual(self.storage.list_characters("player"), [])
        self.assertTrue(self.storage.delete_character("player", "../evil"))
        self.assertTrue(outside.exists())
        account = self.storage._read_account_file(
            self.storage.account_path("player")
        )
        assert account is not None
        self.assertEqual(account.characters[0], "")

    def test_save_record_validation(self):
        self.assertFalse(self.storage.save_record("Hero", b"short"))
        for bad_name in ("../evil", "a/b", "a\\b", ".."):
            self.assertFalse(
                self.storage.save_record(
                    bad_name, make_record("Hero", size=500)
                )
            )
        self.assertFalse((self.storage.userdata_dir / "evil.dat").exists())
        bad = bytearray(make_record("Hero", size=500))
        for size in (0, -1, p.TRANS_RECORD_DATA_SIZE + 1, 600):
            struct.pack_into("<i", bad, 0, size)
            self.assertFalse(self.storage.save_record("Hero", bytes(bad)))
        self.assertFalse(self.storage.record_path("Hero").exists())

    def test_save_record_padding_truncation_and_backup(self):
        small = make_record("Hero", size=500)
        self.assertTrue(self.storage.save_record("Hero", small))
        first = self.storage.record_path("Hero").read_bytes()
        self.assertEqual(len(first), p.SR_RECORD_DEFAULT_SIZE)
        self.assertEqual(first[: len(small)], small)
        self.assertEqual(first[len(small) :], b"\x00" * (16384 - len(small)))
        self.assertFalse(self.storage.backup_path("Hero").exists())

        second = make_record("Hero", size=p.SR_RECORD_DEFAULT_SIZE)
        self.assertTrue(self.storage.save_record("Hero", second))
        self.assertEqual(self.storage.backup_path("Hero").read_bytes(), first)
        self.assertEqual(self.storage.record_path("Hero").read_bytes(), second)

        large = make_record("Hero", size=20000)
        self.assertTrue(self.storage.save_record("Hero", large))
        self.assertEqual(
            self.storage.record_path("Hero").read_bytes(), large[:20000]
        )
        self.assertEqual(self.storage.backup_path("Hero").read_bytes(), second)

        payload = bytearray(make_record("Hero", size=20000))
        payload.extend(b"trailing")
        self.assertTrue(self.storage.save_record("Hero", bytes(payload)))
        self.assertEqual(
            self.storage.record_path("Hero").read_bytes(), bytes(payload[:20000])
        )

    def test_save_record_write_failure(self):
        record = make_record("Hero", size=16384)
        with mock.patch.object(
            GameStorage, "_atomic_write", side_effect=OSError
        ):
            self.assertFalse(self.storage.save_record("Hero", record))
        self.assertFalse(self.storage.record_path("Hero").exists())
        with mock.patch("shutil.copyfile", side_effect=OSError):
            self.assertTrue(self.storage.save_record("Hero", record))


if __name__ == "__main__":
    unittest.main()
