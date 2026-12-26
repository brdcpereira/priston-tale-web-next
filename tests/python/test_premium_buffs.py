from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import sys

sys.path.insert(0, str(ROOT))

from server import protocol as p  # noqa: E402
from server.admin import AdminPolicy  # noqa: E402
from server.config import ServerConfig  # noqa: E402
from server.drops import DropLedger  # noqa: E402
from server.item_info import item_info_from_requirement  # noqa: E402
from server.npc_info import load_npc_script, parse_npc_script  # noqa: E402
from server.premium_buffs import (  # noqa: E402
    BEGINNER_BUFF_EVENT_CODE,
    XMAS_HAT_ITEM_CODE,
    XMAS_HAT_USE_POTION_COUNT,
    BeginnerVisit,
    blessing_from_fields,
    bonus_drop_percent,
    bonus_exp_percent,
    COMBAT_PAUSE_SECONDS,
    buff_command_values,
    buff_status_payload,
    combat_window_open,
    pause_reason,
    beginner_buff_range,
    beginner_visit,
    gm_beginner_day_word,
    local_day,
    xmas_hat_blessing,
)
from server.session import GameProtocol  # noqa: E402
from server.storage import GameStorage  # noqa: E402
from server.world import MonsterDamage, NpcDefinition  # noqa: E402
from server.world_hub import WorldHub  # noqa: E402

NOW = 1_700_000_000
DAY = 86400
TEACHER = (
    ROOT
    / "[project]"
    / "dist"
    / "server"
    / "GameServer"
    / "NPC"
    / "Teacher01.npc"
)


class PremiumBuffRuleTests(unittest.TestCase):
    def test_ranges_and_helpers(self):
        self.assertEqual(beginner_buff_range(1).helper, 1)
        self.assertEqual(beginner_buff_range(20).helper, 1)
        self.assertEqual(beginner_buff_range(21).helper, 2)
        self.assertEqual(beginner_buff_range(60).helper, 3)
        self.assertEqual(beginner_buff_range(61).helper, 3)
        self.assertIsNone(beginner_buff_range(0))
        self.assertIsNone(beginner_buff_range(201))
        self.assertEqual(local_day(NOW), local_day(NOW + 60))

    def test_beginner_visit_day_one_same_day_and_streak(self):
        first = beginner_visit(10, 0, NOW)
        self.assertIsInstance(first, BeginnerVisit)
        self.assertEqual(first.status, "ok")
        blessing = first.blessing
        assert blessing is not None
        self.assertEqual(blessing.helper, 1)
        self.assertEqual(blessing.tier, 1)
        self.assertEqual(blessing.tier_name, "kind")
        self.assertEqual(blessing.helper_name, "Pria")
        self.assertEqual(blessing.exp, 50)
        self.assertEqual(blessing.drop, 30)
        self.assertEqual((blessing.hp, blessing.mp, blessing.absorption), (50, 50, 5))
        self.assertEqual(blessing.minutes, 60)
        self.assertEqual(blessing.end_time, NOW + 3600)
        self.assertEqual(first.day_word & 0xFFFFFF, local_day(NOW))
        self.assertEqual((first.day_word >> 24) & 0xFF, 1)

        same = beginner_visit(10, first.day_word, NOW + 100)
        self.assertEqual(same.status, "already")
        self.assertEqual(same.day_word, first.day_word)

        second = beginner_visit(10, first.day_word, NOW + DAY)
        self.assertEqual(second.status, "ok")
        assert second.blessing is not None
        self.assertEqual((second.blessing.tier, second.blessing.tier_name), (2, "grand"))
        self.assertEqual(second.blessing.exp, 75)
        self.assertEqual(second.blessing.minutes, 120)
        self.assertEqual((second.blessing.hp, second.blessing.mp), (60, 60))
        self.assertEqual(second.blessing.absorption, 7)
        self.assertEqual((second.day_word >> 24) & 0xFF, 2)

        third = beginner_visit(10, second.day_word, NOW + 2 * DAY)
        assert third.blessing is not None
        self.assertEqual((third.blessing.tier, third.blessing.tier_name), (3, "divine"))
        self.assertEqual(third.blessing.exp, 100)
        self.assertEqual(third.blessing.minutes, 180)
        self.assertEqual(third.blessing.absorption, 10)
        fourth = beginner_visit(10, third.day_word, NOW + 3 * DAY)
        self.assertEqual((fourth.day_word >> 24) & 0xFF, 3)

        skipped = beginner_visit(10, fourth.day_word, NOW + 5 * DAY)
        assert skipped.blessing is not None
        self.assertEqual(skipped.blessing.tier, 1)
        self.assertEqual((skipped.day_word >> 24) & 0xFF, 1)

    def test_beginner_visit_level_ranges_and_too_high(self):
        high = beginner_visit(200, 0, NOW)
        assert high.blessing is not None
        self.assertEqual(high.blessing.helper_name, "Tairee")
        self.assertEqual(
            (high.blessing.hp, high.blessing.mp, high.blessing.absorption),
            (400, 400, 40),
        )
        rejected = beginner_visit(201, 0, NOW)
        self.assertEqual(rejected.status, "level")
        self.assertIsNone(rejected.blessing)

    def test_gm_day_word_and_xmas_hat(self):
        word = gm_beginner_day_word(2, NOW)
        self.assertEqual(word & 0xFFFFFF, (local_day(NOW) - 1) & 0xFFFFFF)
        self.assertEqual((word >> 24) & 0xFF, 2)
        self.assertEqual(gm_beginner_day_word(0, NOW), 0)
        self.assertEqual((gm_beginner_day_word(99, NOW) >> 24) & 0xFF, 3)
        xmas = xmas_hat_blessing(10, NOW)
        self.assertEqual(xmas.kind, "xmas")
        self.assertEqual(xmas.minutes, 24 * 60)
        self.assertEqual(xmas.end_time, NOW + DAY)
        self.assertEqual(xmas.helper, 1)
        self.assertEqual((xmas.tier, xmas.exp, xmas.drop), (1, 50, 30))
        self.assertEqual((xmas.hp, xmas.mp, xmas.absorption), (50, 50, 5))
        high = xmas_hat_blessing(9999, NOW)
        self.assertEqual(high.helper, 3)
        self.assertEqual(high.hp, 400)

    def test_fields_roundtrip_and_bonuses(self):
        beginner = beginner_visit(30, 0, NOW).blessing
        xmas = xmas_hat_blessing(30, NOW)
        assert beginner is not None
        decoded = blessing_from_fields(
            "beginner",
            end_time=beginner.end_time,
            info=beginner.info_word,
            hp_mp=beginner.hp_mp_word,
            absorb=beginner.absorb_word,
        )
        self.assertEqual(decoded, beginner)
        self.assertIsNone(blessing_from_fields("beginner", end_time=0, info=0, hp_mp=0, absorb=0))
        self.assertIsNone(blessing_from_fields("beginner", end_time=NOW, info=0x0100, hp_mp=0, absorb=0))
        self.assertEqual(bonus_exp_percent(beginner, xmas, NOW), 100)
        self.assertEqual(bonus_drop_percent(beginner, xmas, NOW), 60)
        self.assertEqual(bonus_exp_percent(beginner, xmas, NOW + 3600), 50)
        self.assertEqual(bonus_exp_percent(beginner, xmas, NOW + DAY), 0)
        self.assertEqual(bonus_exp_percent(beginner, None, beginner.end_time), 0)
        self.assertEqual(buff_command_values(beginner, NOW), (3600, beginner.info_word, beginner.hp_mp_word, beginner.absorb_word))
        self.assertEqual(buff_command_values(beginner, beginner.end_time), (0, 0, 0, 0))
        self.assertEqual(buff_command_values(None, NOW), (0, 0, 0, 0))


class CombatPauseRuleTests(unittest.TestCase):
    def test_combat_window_and_pause_reasons(self):
        self.assertFalse(combat_window_open(0, NOW))
        self.assertFalse(combat_window_open(NOW, NOW - 1))
        self.assertTrue(combat_window_open(NOW, NOW))
        self.assertTrue(combat_window_open(NOW, NOW + 1))
        self.assertTrue(
            combat_window_open(NOW, NOW + COMBAT_PAUSE_SECONDS - 1)
        )
        self.assertFalse(
            combat_window_open(NOW, NOW + COMBAT_PAUSE_SECONDS)
        )
        self.assertEqual(pause_reason(0, False, False, NOW, NOW), "expired")
        self.assertEqual(pause_reason(10, True, False, NOW, NOW), "manual")
        self.assertEqual(pause_reason(10, False, True, NOW, NOW), "city")
        self.assertEqual(pause_reason(10, False, False, 0, NOW), "no_combat")
        self.assertEqual(
            pause_reason(10, False, False, NOW, NOW + COMBAT_PAUSE_SECONDS),
            "idle",
        )
        self.assertEqual(pause_reason(10, False, False, NOW, NOW + 1), "")

    def test_buff_status_payload_running_and_paused(self):
        info = 1 | (1 << 8) | (50 << 16) | (30 << 24)
        hpmp = 50 | (50 << 16)
        absorb = 5 | (60 << 16)
        running = buff_status_payload(
            "beginner",
            remaining=120,
            info=info,
            hp_mp=hpmp,
            absorb=absorb,
            manual_pause=False,
            in_city=False,
            last_monster_hit_time=NOW,
            now=NOW + 10,
        )
        self.assertTrue(running["running"])
        self.assertEqual(running["paused_reason"], "none")
        self.assertEqual(running["helper_name"], "Pria")
        self.assertEqual(running["tier_name"], "kind")
        self.assertEqual(running["exp"], 50)
        self.assertEqual(running["minutes"], 60)
        paused = buff_status_payload(
            "beginner",
            remaining=120,
            info=info,
            hp_mp=hpmp,
            absorb=absorb,
            manual_pause=True,
            in_city=True,
            last_monster_hit_time=NOW,
            now=NOW + 10,
        )
        self.assertFalse(paused["running"])
        self.assertEqual(paused["paused_reason"], "manual")
        self.assertTrue(paused["manual_paused"])
        self.assertTrue(paused["in_city"])
        expired = buff_status_payload(
            "xmas",
            remaining=0,
            info=0,
            hp_mp=0,
            absorb=0,
            manual_pause=False,
            in_city=False,
            last_monster_hit_time=0,
            now=NOW,
        )
        self.assertFalse(expired["active"])
        self.assertFalse(expired["running"])
        self.assertEqual(expired["paused_reason"], "expired")
        self.assertEqual(expired["helper_name"], "")


class RecordPremiumBuffLayoutTests(unittest.TestCase):
    def test_offsets_match_legacy_sGAME_SAVE_INFO_layout(self):
        base = p.RECORD_GAME_SAVE_OFFSET
        self.assertEqual(p.SAVE_SKILL5_OFFSET - base, 376)
        self.assertEqual(p.SAVE_BEGINNER_BUFF_OFFSET - base, 392)
        self.assertEqual(p.SAVE_XMAS_HAT_OFFSET - base, 412)

    def test_build_parse_and_write_premium_buffs(self):
        buffs = p.RecordPremiumBuffs(
            beginner_time=NOW + 3600,
            beginner_info=0x1E320101,
            beginner_hpmp=0x00320032,
            beginner_absorb=0x003C0005,
            beginner_day=0x03012345,
            xmas_time=NOW + DAY,
            xmas_info=0x1E320101,
            xmas_hpmp=0x00320032,
            xmas_absorb=0x05A00005,
        )
        record = p.build_record(size=16384, name="Hero", premium_buffs=buffs)
        self.assertEqual(p.parse_record_premium_buffs(record), buffs)
        update = p.RecordPremiumBuffs(beginner_day=0x01000001)
        payload = bytearray(record)
        p.write_record_premium_buffs(payload, update)
        self.assertEqual(p.parse_record_premium_buffs(bytes(payload)), update)
        with self.assertRaises(p.ProtocolError):
            p.parse_record_premium_buffs(b"\x00" * 32)
        with self.assertRaises(p.ProtocolError):
            p.write_record_premium_buffs(bytearray(32), update)


class NpcEventCodeTests(unittest.TestCase):
    def test_npc_script_event_code(self):
        definition = parse_npc_script(
            '*이름\t"도우미"\n*모양파일\t"t.ini"\n*이벤트코드\t121\n'
        )
        self.assertEqual(definition.event_code, 121)
        self.assertEqual(definition.to_dict()["event_code"], 121)
        self.assertEqual(
            NpcDefinition.from_dict(definition.to_dict()).event_code, 121
        )

    @unittest.skipUnless(TEACHER.exists(), "Teacher01.npc ausente")
    def test_real_teacher_script_has_event_code_121(self):
        definition = load_npc_script(TEACHER)
        self.assertEqual(definition.event_code, BEGINNER_BUFF_EVENT_CODE)


class PremiumBuffSessionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.storage = GameStorage(self.root)
        self.storage.ensure_account("player")
        self.assertTrue(self.storage.create_character("player", "Hero"))
        self.now = [NOW]
        self.mono = [100.0]
        self.hub = WorldHub()
        self.config = ServerConfig()
        self.config.offline_mode = True
        self.policy = AdminPolicy.from_dict(
            {
                "admins": [
                    {
                        "account": "ADMIN",
                        "character": "GMHero",
                        "ip": "127.0.0.1",
                        "level": 5,
                    }
                ]
            }
        )
        self.ledger = DropLedger(self.root / "drops.jsonl")
        self.protocol = GameProtocol(
            self.config,
            self.storage,
            admin_policy=self.policy,
            clock=lambda: self.now[0],
            monotonic=lambda: self.mono[0],
            world_hub=self.hub,
            drop_ledger=self.ledger,
        )
        self.protocol.state.account = "player"
        self.protocol.state.authenticated = True
        self.protocol.state.in_world = True
        self.protocol.state.character = "Hero"
        self.protocol.state.object_serial = 77
        self.protocol.state.world_position = (10, 0, 30)
        self.protocol.state.world_area = 0

    def tearDown(self):
        self._tmp.cleanup()

    def save_record(self, level=10, buffs=None, save_time=NOW):
        record = p.build_record(
            size=16384,
            name="Hero",
            level=level,
            life=100,
            life_max=100,
            mana=50,
            mana_max=50,
            stamina=100,
            stamina_max=100,
            weight=0,
            weight_max=1000,
            save_time=save_time,
            premium_buffs=buffs,
        )
        self.assertTrue(self.storage.save_record("Hero", record))
        return record

    def load_character(self, level=10, buffs=None, save_time=NOW):
        self.save_record(level=level, buffs=buffs, save_time=save_time)
        self.protocol.handle_packet(
            p.pack_char_command(p.SM_TRANSCODE_GETRECORDDATA, name="Hero")
        )
        self.assertEqual(self.protocol.state.character_level, level)

    def attack_packet(self, target, count=1):
        data = bytearray(p.TRANS_ATTACK_DAMAGE_SIZE)
        struct.pack_into(
            "<iiIII",
            data,
            0,
            p.TRANS_ATTACK_DAMAGE_SIZE,
            p.SM_TRANSCODE_ATTACK_DAMAGE,
            0,
            77,
            target,
        )
        struct.pack_into("<5i", data, 20, 0, 0, 0, 0, 0)
        struct.pack_into("<2h", data, 40, 1, 2)
        struct.pack_into("<I", data, 56, count)
        struct.pack_into("<i", data, 60, count)
        return bytes(data)

    def test_helper_npc_daily_blessing_persists_and_stacks_days(self):
        self.load_character(level=10)
        helper = NpcDefinition(
            "Pria",
            "t.ini",
            event_code=BEGINNER_BUFF_EVENT_CODE,
        )
        self.protocol._npc_world().spawn(helper, (10, 0, 30), serial=500)
        replies = self.protocol.handle_packet(self.attack_packet(500, 1))
        self.assertEqual(len(replies), 2)
        command = p.unpack_command(replies[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_BEGINNER_BUFF)
        self.assertEqual(command.wparam, 3600)
        expected_info = 1 | (1 << 8) | (50 << 16) | (30 << 24)
        self.assertEqual(command.lparam, expected_info)
        self.assertEqual(command.sparam, 50 | (50 << 16))
        self.assertEqual(command.eparam, 5 | (60 << 16))
        self.assertIn(b"Pria's kind blessing is upon you for 60 minutes", replies[1])
        record = self.storage.load_named_record("Hero")
        assert record is not None
        saved = p.parse_record_premium_buffs(record)
        self.assertEqual(saved.beginner_time, NOW + 3600)
        self.assertEqual(saved.beginner_info, expected_info)
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3600)
        self.assertFalse(self.protocol.state.beginner_buff_running)
        self.assertEqual(saved.beginner_day & 0xFFFFFF, local_day(NOW))
        self.assertEqual((saved.beginner_day >> 24) & 0xFF, 1)

        # Too fast repeat is ignored.
        self.mono[0] = 101.0
        self.assertEqual(self.protocol.handle_packet(self.attack_packet(500, 2)), [])
        # Same day again after the 1.5 s window: graceful message.
        self.mono[0] = 200.0
        same = self.protocol.handle_packet(self.attack_packet(500, 3))
        self.assertEqual(len(same), 1)
        self.assertIn(b"already blessed you today", same[0])
        # Server clock still hasn't changed; grant remains active/paused.
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3600)
        self.assertFalse(self.protocol.state.beginner_buff_running)

        # Next day: grand tier.
        self.now[0] += DAY
        self.mono[0] = 300.0
        next_day = self.protocol.handle_packet(self.attack_packet(500, 4))
        self.assertEqual(len(next_day), 2)
        command = p.unpack_command(next_day[0])
        self.assertEqual(command.wparam, 7200)
        self.assertEqual((command.lparam >> 8) & 0xFF, 2)
        self.assertEqual((command.lparam >> 16) & 0xFF, 75)
        self.assertEqual(command.sparam, 60 | (60 << 16))
        self.assertEqual(command.eparam, 7 | (120 << 16))
        self.assertIn(b"grand blessing is upon you for 120 minutes", next_day[1])

        # Day after next: divine; skipping two days resets to kind.
        self.now[0] += DAY
        self.mono[0] = 400.0
        divine = self.protocol.handle_packet(self.attack_packet(500, 5))
        self.assertEqual(p.unpack_command(divine[0]).wparam, 10800)
        self.assertEqual(p.unpack_command(divine[0]).eparam, 10 | (180 << 16))
        self.now[0] += 2 * DAY
        self.mono[0] = 500.0
        reset = self.protocol.handle_packet(self.attack_packet(500, 6))
        self.assertEqual(p.unpack_command(reset[0]).wparam, 3600)
        self.assertEqual((p.unpack_command(reset[0]).lparam >> 8) & 0xFF, 1)

    def test_helper_rejects_high_level_and_non_helper_npc(self):
        self.load_character(level=201)
        helper = NpcDefinition("Pria", "t.ini", event_code=121)
        self.protocol._npc_world().spawn(helper, (10, 0, 30), serial=500)
        replies = self.protocol.handle_packet(self.attack_packet(500, 1))
        self.assertEqual(len(replies), 1)
        self.assertIn(b"grown strong", replies[0])
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 0)
        other = NpcDefinition("Guard", "g.ini")
        self.protocol._npc_world().spawn(other, (10, 0, 30), serial=501)
        self.mono[0] = 200.0
        self.assertEqual(self.protocol.handle_packet(self.attack_packet(501, 2)), [])

    def test_gm_beginner_buff_and_xmas_hat_use(self):
        self.load_character(level=30)
        admin = GameProtocol(
            self.config,
            self.storage,
            admin_policy=self.policy,
            clock=lambda: self.now[0],
            monotonic=lambda: self.mono[0],
            world_hub=self.hub,
        )
        admin.state.account = "ADMIN"
        admin.state.character = "GMHero"
        admin.state.authenticated = True
        admin.state.in_world = True
        admin.state.object_serial = 99
        admin.state.character_level = 10

        # /BeginnerBuff 2 sets the day word as of yesterday.
        replies = admin._handle_chat_command(b"/BeginnerBuff 2")
        self.assertTrue(any(b"Beginner buff: 2 day(s)" in r for r in replies))
        self.assertEqual(admin.state.beginner_buff_day, gm_beginner_day_word(2, NOW))
        off_replies = admin._handle_chat_command(b"/BeginnerBuff off")
        self.assertEqual(admin.state.beginner_buff_remaining, 0)
        self.assertTrue(any(b"Beginner buff ended" in r for r in off_replies))

        # /XmasHat adds SP170 to the record and persists it.
        replies = self.protocol._handle_chat_command(b"/XmasHat")
        self.assertTrue(any(b"Santa Hat is in your bag" in r for r in replies))
        self.assertEqual(len(self.protocol.state.record_items), 1)
        item = self.protocol.state.record_items[0]
        self.assertEqual(item.code, XMAS_HAT_ITEM_CODE)
        self.assertEqual(item.name, "Santa Hat")
        self.assertEqual(self.protocol.state.weight, 1)
        raw = self.storage.load_named_record("Hero")
        assert raw is not None
        self.assertEqual(len(p.parse_record_items(raw)), 1)

        # Use it through the throw-to-use path (PotionCount=100).
        requirement = self.protocol.item_requirements.get(XMAS_HAT_ITEM_CODE)
        assert requirement is not None
        info = item_info_from_requirement(requirement, head=item.head)
        info.set(72, "<i", XMAS_HAT_USE_POTION_COUNT)
        checksum = info.seal(item.head)
        packet = (
            struct.pack(
                "<2i",
                p.TRANS_ITEMINFO_SIZE,
                p.SM_TRANSCODE_THROWITEM,
            )
            + info.to_bytes()
            + struct.pack("<7i", 10, 0, 30, 0, 0, 0, 0)
        )
        # record item checksum matches because offset 72 is outside CHECK_RANGES
        self.assertEqual(checksum, item.checksum)
        replies = self.protocol.handle_packet(packet)
        self.assertEqual(len(replies), 2)
        command = p.unpack_command(replies[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_XMAS_HAT)
        self.assertEqual(command.wparam, DAY)
        self.assertEqual((command.lparam & 0xFF), 2)
        self.assertEqual((command.lparam >> 8) & 0xFF, 1)
        self.assertIn(b"Stonia's kind blessing", replies[1])
        self.assertEqual(self.protocol.state.record_items, ())
        self.assertEqual(self.protocol.state.weight, 0)
        saved = p.parse_record_premium_buffs(
            self.storage.load_named_record("Hero")
        )
        self.assertEqual(saved.xmas_time, NOW + DAY)
        self.assertEqual(saved.xmas_absorb, 5 | (1440 << 16))
        self.assertEqual(self.protocol.state.xmas_hat_remaining, DAY)
        self.assertFalse(self.protocol.state.xmas_hat_running)

        # Throw again without ownership: ignored.
        self.assertEqual(self.protocol.handle_packet(packet), [])

    def test_exp_bonus_and_persisted_loading_and_record_overlay(self):
        beginner = beginner_visit(10, 0, NOW).blessing
        xmas = xmas_hat_blessing(10, NOW)
        assert beginner is not None
        buffs = p.RecordPremiumBuffs(
            beginner_time=beginner.end_time,
            beginner_info=beginner.info_word,
            beginner_hpmp=beginner.hp_mp_word,
            beginner_absorb=beginner.absorb_word,
            beginner_day=0x01000001,
            xmas_time=xmas.end_time,
            xmas_info=xmas.info_word,
            xmas_hpmp=xmas.hp_mp_word,
            xmas_absorb=xmas.absorb_word,
        )
        self.load_character(level=10, buffs=buffs)
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3600)
        self.assertEqual(self.protocol.state.xmas_hat_remaining, DAY)
        self.assertEqual(self.protocol._premium_exp_bonus(NOW), 100)
        self.assertEqual(self.protocol._premium_drop_bonus(NOW), 60)
        self.protocol.state.character = "Hero"
        result = MonsterDamage(
            serial=9,
            definition=NpcDefinition(
                "Hound", "h.ini", monster=True, exp_reward=100
            ),
            damage=10,
            life=0,
            killed=True,
            position=(10, 0, 30),
            angle=(0, 0, 0),
        )
        replies: list[bytes] = []
        self.protocol._award_monster_exp(result, replies)
        command = p.unpack_command(replies[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_ADDEXP)
        self.assertEqual(command.wparam, 200)

        # Expired/zero-remaining record is not loaded as active.
        self.now[0] = NOW + 2 * DAY
        expired = p.RecordPremiumBuffs(
            beginner_time=NOW,
            beginner_info=beginner.info_word,
            xmas_time=NOW,
            xmas_info=xmas.info_word,
        )
        self.load_character(level=10, buffs=expired, save_time=NOW)
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 0)
        self.assertEqual(self.protocol.state.xmas_hat_remaining, 0)
        self.assertEqual(self.protocol._premium_exp_bonus(self.now[0]), 0)

        # Client record save cannot overwrite server buff fields.
        self.protocol.state.beginner_buff_remaining = 3 * DAY
        self.protocol.state.beginner_buff_info = 0x1E320101
        self.protocol.state.beginner_buff_hpmp = 0x00320032
        self.protocol.state.beginner_buff_absorb = 0x003C0005
        self.protocol.state.beginner_buff_day = 0x01000001
        replies = []
        for record_chunk in p.record_chunks(
            p.build_record(size=16384, name="Hero", save_time=1)
        ):
            replies = self.protocol.handle_packet(record_chunk.to_bytes())
        self.assertEqual(p.unpack_command(replies[0]).wparam, 1)
        saved_raw = self.storage.load_named_record("Hero")
        assert saved_raw is not None
        saved = p.parse_record_premium_buffs(saved_raw)
        self.assertEqual(saved.beginner_time, self.now[0] + 3 * DAY)
        self.assertEqual(saved.beginner_info, 0x1E320101)
        self.assertEqual(p.parse_record_header(saved_raw).save_time, self.now[0])

    def test_combat_timer_runs_attacking_then_pauses_in_city_or_idle(self):
        self.hub.npc_world.catalog = (
            NpcDefinition("Hound", "h.ini", monster=True, area=3),
        )
        self.protocol.state.world_area = 3
        self.load_character(level=10)
        helper = NpcDefinition("Pria", "t.ini", event_code=121)
        self.protocol._npc_world().spawn(helper, (10, 0, 30), serial=500)
        self.protocol.handle_packet(self.attack_packet(500, 1))
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3600)
        self.assertFalse(self.protocol.state.beginner_buff_running)

        self.protocol._npc_world().spawn(
            NpcDefinition("Hound", "h.ini", monster=True, life_max=10000),
            (10, 0, 30),
            serial=600,
        )
        replies = self.protocol.handle_packet(self.attack_packet(600, 2))
        self.assertEqual(
            [p.unpack_command(reply).code for reply in replies],
            [p.SM_TRANSCODE_BEGINNER_BUFF],
        )
        self.assertEqual(p.unpack_command(replies[0]).wparam, 3600)
        self.assertTrue(self.protocol.state.beginner_buff_running)
        self.assertEqual(self.protocol.state.last_monster_hit_time, NOW)

        self.now[0] += 60
        self.protocol._sync_premium_buffs()
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3540)
        self.assertTrue(self.protocol.state.beginner_buff_running)

        self.protocol.handle_packet(self.attack_packet(600, 3))
        self.assertEqual(self.protocol.state.last_monster_hit_time, NOW + 60)
        self.now[0] += 300
        self.protocol._sync_premium_buffs()
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3240)
        self.assertFalse(self.protocol.state.beginner_buff_running)
        status = self.protocol.premium_buff_status()
        self.assertEqual(status["beginner"]["paused_reason"], "idle")

        self.now[0] += 1000
        self.protocol._sync_premium_buffs()
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3240)
        self.protocol.handle_packet(self.attack_packet(600, 4))
        self.assertTrue(self.protocol.state.beginner_buff_running)
        self.now[0] += 20
        self.protocol._sync_premium_buffs()
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3220)

        self.protocol.state.world_area = 4
        self.protocol._sync_premium_buffs()
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3220)
        self.assertFalse(self.protocol.state.beginner_buff_running)
        status = self.protocol.premium_buff_status()
        self.assertEqual(status["beginner"]["paused_reason"], "city")
        self.now[0] += 500
        self.protocol._sync_premium_buffs()
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3220)

        self.protocol._npc_world().spawn(
            NpcDefinition("TownDog", "h2.ini", monster=True, life_max=10000),
            (10, 0, 30),
            serial=601,
        )
        self.protocol.handle_packet(self.attack_packet(601, 5))
        self.assertFalse(self.protocol.state.beginner_buff_running)
        self.now[0] += 30
        self.protocol._sync_premium_buffs()
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3220)

    def test_manual_play_pause_and_offline_pause_persistence(self):
        self.hub.npc_world.catalog = (
            NpcDefinition("Hound", "h.ini", monster=True, area=3),
        )
        self.protocol.state.world_area = 3
        self.load_character(level=10)
        helper = NpcDefinition("Pria", "t.ini", event_code=121)
        self.protocol._npc_world().spawn(helper, (10, 0, 30), serial=500)
        self.protocol.handle_packet(self.attack_packet(500, 1))
        self.protocol._npc_world().spawn(
            NpcDefinition("Hound", "h.ini", monster=True, life_max=10000),
            (10, 0, 30),
            serial=600,
        )
        self.protocol.handle_packet(self.attack_packet(600, 2))
        self.now[0] += 10
        self.protocol._sync_premium_buffs()
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3590)

        status = self.protocol.set_premium_buff_paused(
            "beginner", True, self.now[0]
        )
        self.assertFalse(status["beginner"]["running"])
        self.assertEqual(status["beginner"]["paused_reason"], "manual")
        self.now[0] += 100
        self.protocol._sync_premium_buffs()
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3590)
        status = self.protocol.set_premium_buff_paused(
            "beginner", False, self.now[0]
        )
        self.assertTrue(status["beginner"]["running"])
        self.now[0] += 5
        self.protocol._sync_premium_buffs()
        self.assertEqual(self.protocol.state.beginner_buff_remaining, 3585)
        with self.assertRaises(ValueError):
            self.protocol.set_premium_buff_paused("xmas", True, self.now[0])
        with self.assertRaises(ValueError):
            self.protocol.set_premium_buff_paused("other", True, self.now[0])

        self.assertTrue(self.protocol._persist_premium_state())
        saved_at = self.now[0]
        later_now = saved_at + DAY
        offline = GameProtocol(
            self.config,
            self.storage,
            admin_policy=self.policy,
            clock=lambda: later_now,
            monotonic=lambda: 10.0,
            world_hub=self.hub,
            drop_ledger=self.ledger,
        )
        offline.state.account = "player"
        offline.state.character = "Hero"
        offline.state.authenticated = True
        offline.state.in_world = True
        offline.state.object_serial = 78
        offline.state.world_area = 3
        offline.handle_packet(
            p.pack_char_command(p.SM_TRANSCODE_GETRECORDDATA, name="Hero")
        )
        self.assertEqual(offline.state.beginner_buff_remaining, 3585)
        self.assertFalse(offline.state.beginner_buff_running)

    def test_buff_api_status_and_manual_toggle(self):
        import asyncio
        from server.api import GameApi

        self.hub.npc_world.catalog = (
            NpcDefinition("Hound", "h.ini", monster=True, area=3),
        )
        self.protocol.state.world_area = 3
        self.load_character(level=10)
        helper = NpcDefinition("Pria", "t.ini", event_code=121)
        self.protocol._npc_world().spawn(helper, (10, 0, 30), serial=500)
        self.protocol.handle_packet(self.attack_packet(500, 1))
        self.protocol._npc_world().spawn(
            NpcDefinition("Hound", "h.ini", monster=True, life_max=10000),
            (10, 0, 30),
            serial=600,
        )
        self.protocol.handle_packet(self.attack_packet(600, 2))
        self.hub.register(
            77,
            "Hero",
            bytes(p.SM_CHAR_INFO_SIZE),
            (10, 0, 30),
            area=3,
            connection=self.protocol,
            account="player",
        )
        server = type(
            "FakeServer",
            (),
            {
                "storage": self.storage,
                "world_hub": self.hub,
                "item_requirements": self.protocol.item_requirements,
            },
        )()
        server.clock = lambda: self.now[0]
        api = GameApi(server, token="test")

        status = api._character_buffs("Hero")
        self.assertTrue(status["online"])
        self.assertEqual(status["beginner"]["remaining_seconds"], 3600)
        self.assertTrue(status["beginner"]["running"])

        code, payload = asyncio.run(
            api._character_buff_toggle(
                ("characters", "Hero", "buffs", "beginner", "pause"),
                {},
                {},
            )
        )
        self.assertEqual(code, 200)
        self.assertEqual(payload["kind"], "beginner")
        self.assertFalse(payload["buffs"]["beginner"]["running"])
        self.assertEqual(
            payload["buffs"]["beginner"]["paused_reason"], "manual"
        )
        code, payload = asyncio.run(
            api._character_buff_toggle(
                ("characters", "Hero", "buffs", "beginner", "play"),
                {},
                {},
            )
        )
        self.assertEqual(code, 200)
        self.assertTrue(payload["buffs"]["beginner"]["running"])
        from server.api import ApiError
        with self.assertRaises(ApiError):
            asyncio.run(
                api._character_buff_toggle(
                    ("characters", "Hero", "buffs", "bad", "play"),
                    {},
                    {},
                )
            )

    def test_xmas_hat_can_drop_with_christmas_enabled(self):
        self.load_character(level=10)
        self.config.enable_christmas = True
        self.protocol.rng.randrange = lambda n: 0  # type: ignore[method-assign]
        result = MonsterDamage(
            serial=9,
            definition=NpcDefinition(
                "Hound", "h.ini", monster=True, exp_reward=0
            ),
            damage=10,
            life=0,
            killed=True,
            position=(10, 0, 30),
            angle=(0, 0, 0),
        )
        replies: list[bytes] = []
        self.protocol._award_monster_drops(result, replies)
        self.assertEqual(len(self.protocol.ground_items), 1)
        item = next(iter(self.protocol.ground_items._items.values()))
        self.assertEqual(item.code, XMAS_HAT_ITEM_CODE)
        self.assertEqual(item.name, "Santa Hat")


if __name__ == "__main__":
    unittest.main()
