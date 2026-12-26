import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.clan import (  # noqa: E402
    CLAN_MARK_BASE,
    CLAN_RANK_MEMBER,
    CLAN_RANK_OWNER,
    CLAN_RANK_VICE,
    Clan,
    ClanRegistry,
    ClanRules,
    clan_name_ok,
)
from server.protocol import is_valid_clan_mark_bmp  # noqa: E402
from server.storage import GameStorage  # noqa: E402


class ClanRegistryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.storage = GameStorage(self.root)
        self.now = [1000]
        self.registry = ClanRegistry(
            self.storage, clock=lambda: self.now[0]
        )

    def tearDown(self):
        self._tmp.cleanup()

    def make_clan(self, name="Dragons", actor="Hero", level=50):
        self.assertEqual(
            self.registry.create(
                actor=actor,
                account="acc-" + actor,
                level=level,
                job_code=1,
                clan_name=name,
            ),
            1,
        )
        return self.registry.find_by_name(name)

    def join(self, clan, name, level=30):
        self.assertEqual(
            self.registry.invite(
                actor=clan.founder,
                clan_name=clan.name,
                target=name,
                target_account="acc-" + name,
                target_job=2,
                target_level=level,
            ),
            1,
        )

    def test_create_and_lookup(self):
        clan = self.make_clan()
        assert clan is not None
        self.assertEqual(clan.clan_id, 1)
        self.assertEqual(clan.founder, "Hero")
        self.assertEqual(clan.note, "Dragons")
        self.assertEqual(clan.register_time, 1000)
        self.assertEqual(len(clan.members), 1)
        member = clan.member("hero")
        assert member is not None
        self.assertEqual(member.rank, CLAN_RANK_OWNER)
        self.assertEqual(self.registry.next_id, 2)
        self.assertIs(self.registry.find_member("hero")[0], clan)  # type: ignore[index]
        self.assertIs(self.registry.find_by_mark(CLAN_MARK_BASE + 1), clan)
        self.assertEqual(self.registry.mark_number(clan), CLAN_MARK_BASE + 1)
        self.assertTrue(
            is_valid_clan_mark_bmp(
                self.registry.read_mark(CLAN_MARK_BASE + 1)  # type: ignore[arg-type]
            )
        )

    def test_create_rules(self):
        self.assertEqual(
            self.registry.create(
                actor="Low",
                account="a",
                level=39,
                job_code=0,
                clan_name="Wolves",
            ),
            100,
        )
        self.assertEqual(
            self.registry.create(
                actor="Hero",
                account="a",
                level=50,
                job_code=0,
                clan_name="X",
            ),
            3,
        )
        self.make_clan()
        self.assertEqual(
            self.registry.create(
                actor="Hero",
                account="a",
                level=50,
                job_code=0,
                clan_name="Other",
            ),
            2,
        )
        self.assertEqual(
            self.registry.create(
                actor="Other",
                account="a",
                level=50,
                job_code=0,
                clan_name="dragons",
            ),
            3,
        )
        self.assertEqual(
            self.registry.create(
                actor="",
                account="a",
                level=50,
                job_code=0,
                clan_name="Third",
            ),
            100,
        )

    def test_clan_name_ok(self):
        self.assertTrue(clan_name_ok("AB"))
        self.assertTrue(clan_name_ok("Dragons!"))
        self.assertFalse(clan_name_ok("A"))
        self.assertFalse(clan_name_ok("A" * 20))
        self.assertFalse(clan_name_ok("A B"))
        self.assertFalse(clan_name_ok("A=B"))

    def test_save_load_roundtrip(self):
        clan = self.make_clan()
        assert clan is not None
        self.join(clan, "Beta", level=30)
        self.registry.set_rank(clan.founder, "Beta", CLAN_RANK_VICE)
        self.registry.add_money(clan.clan_id, 500)
        self.registry.add_point(clan.clan_id, 7)
        text = self.registry.file_path.read_text(encoding="cp949")
        self.assertIn("NEXTID\t2", text)
        self.assertIn("CLAN\t1\t0\t1000\t500\t7\tDragons", text)
        self.assertIn("NOTE\tDragons", text)
        self.assertIn("FOUNDER\tHero", text)
        self.assertIn("MEMBER\t2\t1\t50\t1000\tacc-Hero\tHero", text)
        self.assertIn("MEMBER\t1\t2\t30\t1000\tacc-Beta\tBeta", text)

        loaded = ClanRegistry(self.storage, clock=lambda: 1000)
        self.assertEqual(len(loaded.clans), 1)
        clan2 = loaded.find_by_name("Dragons")
        assert clan2 is not None
        self.assertEqual(clan2.money, 500)
        self.assertEqual(clan2.point, 7)
        self.assertEqual(clan2.founder, "Hero")
        self.assertEqual(len(clan2.members), 2)
        self.assertEqual(
            loaded.find_member("beta")[1].rank,  # type: ignore[index]
            CLAN_RANK_VICE,
        )
        self.assertEqual(loaded.next_id, 2)

    def test_load_legacy_file(self):
        self.registry.clan_dir.mkdir(parents=True)
        self.registry.file_path.write_text(
            "// comment\r\n"
            "NEXTID\t5\r\n"
            "CLAN\t3\t7\t1234\t10\t0\tOld Clan\r\n"
            "NOTE\t설명없음.\r\n"
            "FOUNDER\tGhost\r\n"
            "MEMBER\t1\t2\t30\t99\tacc\tMember\r\n"
            "MEMBER\t9\t0\t0\t0\ta\tOdd\r\n"
            "MEMBER\t1\t2\t30\t99\tacc\tmember\r\n"
            "END\r\n"
            "CLAN\t0\t0\t0\t0\t0\tBroken\r\n"
            "END\r\n",
            encoding="cp949",
        )
        registry = ClanRegistry(self.storage, clock=lambda: 1000)
        self.assertEqual(len(registry.clans), 1)
        clan = registry.find_by_name("Old Clan")
        assert clan is not None
        self.assertEqual(clan.clan_id, 3)
        self.assertEqual(clan.mark_ver, 7)
        self.assertEqual(clan.register_time, 1234)
        self.assertEqual(clan.note, "Old Clan")
        self.assertEqual(clan.founder, "")
        self.assertEqual(len(clan.members), 2)
        self.assertEqual(clan.member("Odd").rank, CLAN_RANK_MEMBER)  # type: ignore[union-attr]
        self.assertEqual(registry.next_id, 5)

    def test_load_falls_back_to_backup(self):
        self.registry.clan_dir.mkdir(parents=True)
        self.registry.bak_path.write_text(
            "NEXTID\t2\r\nCLAN\t1\t0\t1\t0\t0\tBackup\r\nEND\r\n",
            encoding="cp949",
        )
        registry = ClanRegistry(self.storage, clock=lambda: 1000)
        self.assertIsNotNone(registry.find_by_name("Backup"))

    def test_invite_rules(self):
        clan = self.make_clan()
        assert clan is not None
        self.assertEqual(
            self.registry.invite(
                actor="Hero",
                clan_name="Dragons",
                target="Beta",
            ),
            1,
        )
        self.assertEqual(
            self.registry.invite(
                actor="Beta",
                clan_name="Dragons",
                target="Gamma",
            ),
            0,
        )
        self.assertEqual(
            self.registry.invite(
                actor="Hero",
                clan_name="Other",
                target="Gamma",
            ),
            0,
        )
        self.assertEqual(
            self.registry.invite(
                actor="Hero",
                clan_name="Dragons",
                target="Beta",
            ),
            0,
        )
        self.registry.rules = ClanRules(max_members=2)
        self.assertEqual(
            self.registry.invite(
                actor="Hero",
                clan_name="Dragons",
                target="Gamma",
            ),
            4,
        )
        self.assertEqual(
            self.registry.invite(
                actor="Hero",
                clan_name="",
                target="Gamma",
            ),
            100,
        )

    def test_leave_and_founder(self):
        clan = self.make_clan()
        assert clan is not None
        self.join(clan, "Beta")
        self.assertEqual(self.registry.leave("Beta", "Dragons"), 1)
        self.assertEqual(len(clan.members), 1)
        self.assertEqual(self.registry.leave("Hero", "Dragons"), 4)
        self.assertEqual(self.registry.leave("Nobody", "Dragons"), 0)
        self.assertEqual(self.registry.leave("Beta", ""), 100)

    def test_load_fixes_founder_to_an_owner(self):
        self.registry.clan_dir.mkdir(parents=True)
        self.registry.file_path.write_text(
            "NEXTID\t2\r\n"
            "CLAN\t1\t0\t1\t0\t0\tDragons\r\n"
            "FOUNDER\tGhost\r\n"
            "MEMBER\t2\t0\t10\t1\ta\tReal\r\n"
            "END\r\n",
            encoding="cp949",
        )
        registry = ClanRegistry(self.storage, clock=lambda: 1000)
        clan = registry.find_by_name("Dragons")
        assert clan is not None
        self.assertEqual(clan.founder, "Real")

    def test_disband(self):
        clan = self.make_clan()
        assert clan is not None
        mark = self.registry.mark_number(clan)
        self.join(clan, "Beta")
        self.registry.set_rank("Hero", "Beta", CLAN_RANK_OWNER)
        self.assertEqual(self.registry.disband("Beta", "Dragons"), 1)
        self.assertEqual(len(clan.members), 1)
        self.assertEqual(self.registry.disband("Hero", "Dragons"), 1)
        self.assertEqual(self.registry.clans, [])
        self.assertIsNone(self.registry.read_mark(mark))
        self.assertEqual(self.registry.disband("Hero", "Dragons"), 0)

    def test_kick_rules(self):
        clan = self.make_clan()
        assert clan is not None
        for name in ("Vice", "Member2", "Owner2"):
            self.join(clan, name)
        self.registry.set_rank("Hero", "Vice", CLAN_RANK_VICE)
        self.registry.set_rank("Hero", "Owner2", CLAN_RANK_OWNER)
        code, removed, refused = self.registry.kick(
            "Vice", "Dragons", ["Member2"]
        )
        self.assertEqual((code, removed, refused), (1, ("Member2",), False))
        code, removed, refused = self.registry.kick(
            "Vice", "Dragons", ["Owner2"]
        )
        self.assertEqual((code, removed, refused), (4, (), True))
        code, removed, refused = self.registry.kick(
            "Hero", "Dragons", ["Vice", "Hero"]
        )
        self.assertEqual(code, 1)
        self.assertEqual(removed, ("Vice",))
        self.assertTrue(refused)
        code, removed, _refused = self.registry.kick(
            "Member2", "Dragons", []
        )
        self.assertEqual((code, removed), (0, ()))

    def test_set_rank_limits(self):
        clan = self.make_clan()
        assert clan is not None
        for name in ("A", "B", "C"):
            self.join(clan, name)
        self.registry.rules = ClanRules(max_owners=2, max_vices=1)
        self.assertEqual(
            self.registry.set_rank("Hero", "A", CLAN_RANK_OWNER)[0], 1
        )
        code, message = self.registry.set_rank(
            "Hero", "B", CLAN_RANK_OWNER
        )
        self.assertEqual(code, 3)
        self.assertIn("owners", message)
        self.assertEqual(
            self.registry.set_rank("Hero", "B", CLAN_RANK_VICE)[0], 1
        )
        self.assertEqual(
            self.registry.set_rank("Hero", "C", CLAN_RANK_VICE)[0], 3
        )
        self.assertEqual(
            self.registry.set_rank("A", "Hero", CLAN_RANK_MEMBER)[0], 0
        )
        self.assertEqual(
            self.registry.set_rank("Hero", "Hero", CLAN_RANK_MEMBER)[0], 0
        )
        self.assertEqual(
            self.registry.set_rank("Hero", "A", CLAN_RANK_OWNER)[0], 1
        )
        self.assertEqual(
            self.registry.set_rank("Nobody", "A", CLAN_RANK_VICE)[0], 0
        )

    def test_money(self):
        clan = self.make_clan()
        assert clan is not None
        self.assertEqual(
            self.registry.add_money(clan.clan_id, 100), 100
        )
        self.assertEqual(
            self.registry.add_money(clan.clan_id, -150), None
        )
        self.assertEqual(
            self.registry.add_money(clan.clan_id, -100), 0
        )
        self.assertEqual(
            self.registry.add_money(clan.clan_id, 3_000_000_000),
            2_000_000_000,
        )
        self.assertIsNone(self.registry.add_money(999, 10))

    def test_set_mark(self):
        clan = self.make_clan()
        assert clan is not None
        self.join(clan, "Beta")
        self.registry.set_rank("Hero", "Beta", CLAN_RANK_VICE)
        first = self.registry.mark_number(clan)
        mark = self.registry.read_mark(first)
        assert mark is not None
        self.assertFalse(self.registry.set_mark("Beta", mark))
        self.registry.rules = ClanRules(mark_vice=True)
        self.assertFalse(
            self.registry.set_mark("Beta", b"\x00" * 10)
        )
        self.assertTrue(self.registry.set_mark("Beta", mark))
        self.assertEqual(clan.mark_ver, 1)
        self.assertIsNone(self.registry.read_mark(first))
        self.assertIsNotNone(
            self.registry.read_mark(first + 1_000_000)
        )
        self.assertFalse(self.registry.set_mark("Nobody", mark))

    def test_minimum_members_rule(self):
        clan = self.make_clan()
        assert clan is not None
        self.assertTrue(self.registry.min_rule_on())
        self.assertEqual(clan.below_since, 1000)
        self.assertFalse(self.registry.update_min_state(clan, 2000))
        self.assertEqual(
            self.registry.seconds_left(clan, 2000), 863000
        )
        for index in range(4):
            self.join(clan, f"M{index}")
        self.assertFalse(self.registry.update_min_state(clan, 4000))
        self.assertEqual(clan.below_since, 1000)
        self.join(clan, "M4")
        self.assertEqual(clan.below_since, 0)
        self.assertEqual(
            self.registry.seconds_left(clan, 4000), 0x7FFFFFFF
        )

    def test_remove_expired(self):
        clan = self.make_clan()
        assert clan is not None
        mark = self.registry.mark_number(clan)
        self.registry.remove_expired(1000 + 863999)
        self.assertEqual(len(self.registry.clans), 1)
        removed = self.registry.remove_expired(1000 + 864000)
        self.assertEqual(len(removed), 1)
        self.assertEqual(self.registry.clans, [])
        self.assertIsNone(self.registry.read_mark(mark))
        text = self.registry.removed_log.read_text(encoding="cp949")
        self.assertIn("Dragons", text)

    def test_min_rule_off(self):
        registry = ClanRegistry(
            self.storage,
            ClanRules(min_count=1, remove_days=10),
            clock=lambda: 1000,
        )
        self.assertFalse(registry.min_rule_on())

    def test_default_mark_depends_on_name(self):
        first = ClanRegistry.default_mark(Clan(clan_id=1, name="Dragons"))
        second = ClanRegistry.default_mark(Clan(clan_id=1, name="Wolves"))
        self.assertTrue(is_valid_clan_mark_bmp(first))
        self.assertNotEqual(first, second)
        self.assertEqual(
            first,
            ClanRegistry.default_mark(Clan(clan_id=1, name="Dragons")),
        )


if __name__ == "__main__":
    unittest.main()
