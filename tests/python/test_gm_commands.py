from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from server import protocol as p
from server.admin import AdminPolicy
from server.config import ServerConfig
from server.gm_items import GM_SET_EFFECTS
from server.item_info import item_checksum
from server.item_requirements import item_code_from_name
from server.session import GameProtocol
from server.storage import GameStorage
from server.world_hub import WorldHub


def chat_text(packet: bytes) -> str:
    size, code, _ip = struct.unpack_from("<iii", packet, 0)
    assert size == len(packet)
    assert code == p.SM_TRANSCODE_CHATMESSAGE
    return packet[12:].split(b"\x00", 1)[0].decode("utf-8", "replace")


def packet_code(packet: bytes) -> int:
    return struct.unpack_from("<i", packet, 4)[0]


def chat_messages(packets: list[bytes]) -> list[str]:
    return [
        chat_text(packet)
        for packet in packets
        if len(packet) >= 8
        and packet_code(packet) == p.SM_TRANSCODE_CHATMESSAGE
    ]


def put_items(packets: list[bytes]) -> list[bytes]:
    return [
        packet[8:540]
        for packet in packets
        if len(packet) >= 540
        and packet_code(packet) == p.SM_TRANSCODE_PUTITEM
    ]


def get_item_ack(item: bytes) -> bytes:
    code = struct.unpack_from("<I", item, 24)[0]
    head = struct.unpack_from("<I", item, 4)[0]
    checksum = struct.unpack_from("<I", item, 16)[0]
    eparam = p.SM_TRANSCODE_GETITEM ^ checksum
    return struct.pack(
        "<10i",
        40,
        p.SM_TRANSCODE_GETITEM,
        p.to_signed32(head),
        p.to_signed32(code),
        p.to_signed32(checksum),
        p.to_signed32(eparam),
        0,
        0,
        0,
        0,
    )


class GmCommandTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.storage = GameStorage(Path(self._tmp.name))
        self.hub = WorldHub()
        self.now = [1000]
        self.policy = AdminPolicy.from_dict(
            {
                "admins": [
                    {
                        "account": "ADMIN",
                        "character": "GMHero",
                        "ip": "127.0.0.1",
                        "level": 5,
                    },
                    {
                        "account": "player",
                        "character": "Hero",
                        "ip": "127.0.0.1",
                        "level": 1,
                    },
                ]
            }
        )

    def tearDown(self):
        self._tmp.cleanup()

    def make_protocol(
        self,
        serial: int = 1,
        name: str = "GMHero",
        account: str = "ADMIN",
        *,
        hub: WorldHub | None = None,
        config: ServerConfig | None = None,
        register: bool = True,
        level: int = 120,
        job: int = 1,
    ) -> GameProtocol:
        protocol = GameProtocol(
            config or ServerConfig(),
            self.storage,
            admin_policy=self.policy,
            world_hub=hub,
            remote_ip="127.0.0.1",
            clock=lambda: self.now[0],
        )
        protocol.state.account = account
        protocol.state.character = name
        protocol.state.object_serial = serial
        protocol.state.authenticated = True
        protocol.state.in_world = True
        protocol.state.world_position = (10, 20, 30)
        protocol.state.world_area = 0
        protocol.state.character_level = level
        protocol.state.character_job = job
        protocol.state.life = 100
        protocol.state.life_max = 100
        if hub is not None and register:
            hub.register(
                serial,
                name,
                self.char_info(name, serial),
                protocol.state.world_position,
                area=0,
                connection=protocol,
                account=account,
                remote_ip="127.0.0.1",
                connect_time=100,
            )
        return protocol

    @staticmethod
    def char_info(name: str, serial: int) -> bytes:
        data = bytearray(p.SM_CHAR_INFO_SIZE)
        data[0:32] = p.encode_cstr(name, 32)
        struct.pack_into("<I", data, 160, serial)
        struct.pack_into("<i", data, 184, 120)
        return bytes(data)

    def test_get_command_creates_real_ground_items(self):
        protocol = self.make_protocol()
        result = protocol._handle_chat_command(b"/@get WA130")
        self.assertEqual(
            chat_messages(result),
            ["Item WA130 dropped at your feet"],
        )
        items = protocol.ground_items.snapshot((10, 20, 30), 100)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item.code, 0x01011E00)
        self.assertEqual(item.name, "Verus Axe")
        self.assertEqual((item.x, item.y, item.z), (10, 20, 30))
        data = item.item
        self.assertEqual(
            struct.unpack_from("<I", data, 24)[0],
            item_code_from_name("WA130"),
        )
        self.assertEqual(struct.unpack_from("<i", data, 168)[0], 120)
        current, maximum = struct.unpack_from("<2h", data, 20)
        self.assertGreater(maximum, 0)
        self.assertTrue(146 <= maximum <= 175)
        self.assertTrue(maximum // 2 <= current <= maximum)
        damage_low, damage_high = struct.unpack_from("<2h", data, 100)
        self.assertTrue(129 <= damage_low <= 132)
        self.assertTrue(141 <= damage_high <= 144)
        self.assertEqual(
            struct.unpack_from("<I", data, 16)[0],
            item_checksum(data, struct.unpack_from("<I", data, 4)[0]),
        )

        result = protocol._handle_chat_command(b'/@get "Stone Axe"')
        self.assertEqual(
            chat_messages(result),
            ["Item Stone Axe dropped at your feet"],
        )
        result = protocol._handle_chat_command(b"/@get 0x01010100")
        self.assertEqual(
            chat_messages(result),
            ["Item 0x01010100 dropped at your feet"],
        )
        result = protocol._handle_chat_command(b"/@get DA302")
        self.assertEqual(
            chat_messages(result),
            ["Item DA302 dropped at your feet"],
        )
        codes = {
            item.code
            for item in protocol.ground_items.snapshot((10, 20, 30), 100)
        }
        self.assertEqual(
            codes,
            {0x01011E00, 0x02017500, 0x01010100},
        )

        before = len(protocol.ground_items)
        result = protocol._handle_chat_command(b"/@get NotAnItem")
        self.assertEqual(
            chat_messages(result),
            ["> No item has the code 'NotAnItem'."],
        )
        result = protocol._handle_chat_command(b'/@get "Royal Suit"')
        self.assertIn("unique item", chat_messages(result)[0])
        self.assertEqual(len(protocol.ground_items), before)

    def test_get_item_ack_echoes_offered_item_and_pickup(self):
        protocol = self.make_protocol()
        play = protocol._handle_chat_command(b"/@get WA130")
        self.assertTrue(
            any(
                len(packet) >= 16
                and packet_code(packet) == p.SM_TRANSCODE_PLAYITEM
                for packet in play
            )
        )
        action = struct.pack(
            "<7i", 28, p.SM_TRANSCODE_PUTITEM, 0, 10, 20, 30, 0
        )
        replies = protocol.handle_packet(action)
        offered = put_items(replies)
        self.assertEqual(len(offered), 1)
        item = offered[0]
        self.assertEqual(struct.unpack_from("<I", item, 24)[0], 0x01011E00)
        ack = get_item_ack(item)
        echo = protocol.handle_packet(ack)
        self.assertEqual(echo, [ack[:40]])
        self.assertEqual(protocol.handle_packet(ack), [])
        self.assertEqual(
            struct.unpack_from("<I", item, 16)[0],
            item_checksum(item, struct.unpack_from("<I", item, 4)[0]),
        )

    def test_agingsetting_creates_aged_ground_item(self):
        protocol = self.make_protocol()
        result = protocol._handle_chat_command(
            b"/AgingSetting WA130 10 1"
        )
        self.assertEqual(
            chat_messages(result),
            ["Aged item: WA130 grade=10 class=1"],
        )
        self.assertTrue(
            any(
                packet_code(packet) == p.SM_TRANSCODE_PLAYITEM
                for packet in result
            )
        )
        item = protocol.ground_items.snapshot((10, 20, 30), 100)[0]
        self.assertEqual(item.code, 0x01011E00)
        self.assertEqual(struct.unpack_from("<h", item.item, 476)[0], 10)
        self.assertEqual(
            struct.unpack_from("<i", item.item, 168)[0], 125
        )
        self.assertEqual(struct.unpack_from("<I", item.item, 468)[0], 2)
        result = protocol._handle_chat_command(
            b"/AgingSetting Missing 1 1"
        )
        self.assertEqual(
            chat_messages(result),
            ["> No item has the code 'Missing'."],
        )
        result = protocol._handle_chat_command(b"/AgingSetting WA130 1")
        self.assertEqual(
            chat_messages(result),
            ["Usage: /AgingSetting <item code> <grade> <class code>"],
        )

    def test_put_delivers_to_other_player_and_self(self):
        target = self.make_protocol(
            2, "Bravo", "player", hub=self.hub, level=50, job=2
        )
        admin = self.make_protocol(hub=self.hub)
        self.hub.drain()

        result = admin._handle_chat_command(b'/@put Bravo "Stone Axe"')
        self.assertEqual(
            chat_messages(result),
            ["Item Stone Axe given to Bravo"],
        )
        self.assertEqual(put_items(result), [])
        pending = self.hub.drain()
        self.assertIn(2, pending)
        packets = pending[2]
        self.assertTrue(
            any(packet_code(packet) == p.SM_TRANSCODE_PUTITEM for packet in packets)
        )
        put_packet = next(
            packet
            for packet in packets
            if packet_code(packet) == p.SM_TRANSCODE_PUTITEM
        )
        item = put_packet[8:540]
        self.assertEqual(struct.unpack_from("<I", item, 24)[0], 0x01010100)
        self.assertEqual(struct.unpack_from("<i", item, 168)[0], 0)
        self.assertEqual(len(target._pending_items), 1)
        ack = get_item_ack(item)
        self.assertEqual(target.handle_packet(ack), [ack[:40]])

        result = admin._handle_chat_command(b"/@put GMHero WA130")
        self.assertEqual(
            chat_messages(result),
            ["Item WA130 given to GMHero"],
        )
        self.assertEqual(len(put_items(result)), 1)
        self.assertEqual(len(admin._pending_items), 1)

        result = admin._handle_chat_command(b"/@put Nobody WA130")
        self.assertEqual(chat_messages(result), ["Nobody is not online."])
        result = admin._handle_chat_command(b"/@put Bravo Missing")
        self.assertEqual(
            chat_messages(result),
            ["> No item has the code 'Missing'."],
        )
        result = admin._handle_chat_command(b"/@put Bravo")
        self.assertEqual(
            chat_messages(result),
            ["Usage: /@put <name> <item code>"],
        )
        result = admin._handle_chat_command(b'/@put Bravo "Royal Suit"')
        self.assertIn("unique item", chat_messages(result)[0])

    def test_deckmeout_command_sends_mask_and_items(self):
        protocol = self.make_protocol(level=120, job=1)
        result = protocol._handle_chat_command(b"/DeckMeOut! 5")
        command = p.unpack_command(result[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_GM_DECKOUT)
        self.assertEqual(command.wparam, 0x0BFE)
        items = put_items(result)
        self.assertEqual(len(items), 9)
        self.assertEqual(command.lparam, 9)
        self.assertEqual(
            [
                struct.unpack_from("<I", item, 24)[0]
                for item in items[:2]
            ],
            [
                item_code_from_name("WA130"),
                item_code_from_name("DA302"),
            ],
        )
        self.assertEqual(
            struct.unpack_from("<i", items[0], 168)[0], 120
        )
        self.assertEqual(
            struct.unpack_from("<h", items[0], 476)[0], 5
        )
        self.assertTrue(
            any(
                message.startswith("> Best gear equipped: 9 items")
                and "aged +5" in message
                for message in chat_messages(result)
            )
        )
        self.assertEqual(len(protocol._pending_items), 9)
        ack = get_item_ack(items[0])
        self.assertEqual(protocol.handle_packet(ack), [ack[:40]])

        caster = self.make_protocol(
            3, "GMHero", "ADMIN", hub=None, level=120, job=7
        )
        result = caster._handle_chat_command(b"/DeckMeOut!")
        caster_items = put_items(result)
        caster_codes = [
            struct.unpack_from("<I", item, 24)[0] for item in caster_items
        ]
        self.assertEqual(
            caster_codes[0], item_code_from_name("WM130")
        )
        self.assertEqual(
            caster_codes[1], item_code_from_name("DA402")
        )
        command = p.unpack_command(result[0])
        self.assertEqual(command.lparam, len(caster_items))

    def test_set_effect_command_generates_items_by_class(self):
        protocol = self.make_protocol(level=120, job=1)
        result = protocol._handle_chat_command(b"/set_effect 1")
        self.assertIn(
            "Set effect 1: Verus weapon + armor [Force of Ancients]: "
            "2 items.",
            chat_messages(result),
        )
        items = put_items(result)
        self.assertEqual(
            [
                struct.unpack_from("<I", item, 24)[0]
                for item in items
            ],
            [
                item_code_from_name("DA302"),
                item_code_from_name("WA130"),
            ],
        )
        self.assertEqual(len(protocol._pending_items), 2)

        caster = self.make_protocol(
            4, "GMHero", "ADMIN", hub=None, level=120, job=7
        )
        result = caster._handle_chat_command(b"/set_effect 1")
        caster_items = put_items(result)
        self.assertEqual(
            [
                struct.unpack_from("<I", item, 24)[0]
                for item in caster_items
            ],
            [
                item_code_from_name("DA402"),
                item_code_from_name("WM131"),
            ],
        )

        result = protocol._handle_chat_command(b"/set_effect 2")
        items = put_items(result)
        self.assertEqual(
            [
                struct.unpack_from("<I", item, 24)[0]
                for item in items
            ],
            [
                item_code_from_name("DG128"),
                item_code_from_name("DB128"),
                item_code_from_name("OA228"),
            ],
        )

        result = protocol._handle_chat_command(b"/set_effect 0")
        messages = chat_messages(result)
        self.assertEqual(
            messages[0],
            f"> Usage: /set_effect 1-{len(GM_SET_EFFECTS)}",
        )
        self.assertEqual(len(messages), len(GM_SET_EFFECTS) + 1)
        self.assertEqual(put_items(result), [])

    def test_init_premiumitem_requires_active_timer(self):
        protocol = self.make_protocol()
        result = protocol._handle_chat_command(b"/init_premiumitem 2")
        self.assertEqual(
            chat_messages(result),
            ["No active premium item 2."],
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(
            chat_messages(protocol._handle_chat_command(b"/get_primitem")),
            ["Premium items: no active premium time"],
        )
        protocol.state.premium_items[2] = self.now[0] + 3600
        result = protocol._handle_chat_command(b"/init_premiumitem 2")
        self.assertEqual(len(result), 2)
        command = p.unpack_command(result[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_PREMIUMITEM_INIT)
        self.assertEqual(command.wparam, 2)
        self.assertEqual(
            chat_text(result[1]), "(EXP Potion)Item Init Success"
        )
        self.assertNotIn(2, protocol.state.premium_items)
        self.assertEqual(
            chat_messages(protocol._handle_chat_command(b"/get_primitem")),
            ["Premium items: no active premium time"],
        )
        protocol.state.premium_items[6] = self.now[0] + 125
        self.assertEqual(
            chat_messages(protocol._handle_chat_command(b"/get_primitem")),
            ["Premium items: 6 (Mana Reduce Potion) 2 min"],
        )
        result = protocol._handle_chat_command(b"/init_premiumitem 99")
        self.assertEqual(
            chat_messages(result),
            ["Usage: /init_premiumitem <1-13>"],
        )

    def test_gm_access_levels_and_gm_cheats(self):
        player = self.make_protocol(
            5, "Hero", "player", hub=None, level=120, job=1
        )
        for command in (
            b"/@get WA130",
            b"/@put Hero WA130",
            b"/AgingSetting WA130 1 1",
            b"/DeckMeOut!",
            b"/set_effect 1",
            b"/init_premiumitem 2",
        ):
            self.assertEqual(
                chat_messages(player._handle_chat_command(command)),
                ["Access denied."],
                command,
            )

        cheats_config = ServerConfig()
        cheats_config.gm_cheats = True
        cheater = self.make_protocol(
            6,
            "Hero",
            "player",
            hub=None,
            config=cheats_config,
            level=120,
            job=1,
        )
        self.assertIn(
            "Item WA130 dropped at your feet",
            chat_messages(cheater._handle_chat_command(b"/@get WA130")),
        )
        self.assertEqual(
            len(put_items(cheater._handle_chat_command(b"/set_effect 1"))),
            2,
        )
        self.assertEqual(
            len(put_items(cheater._handle_chat_command(b"/DeckMeOut!"))),
            9,
        )
        self.assertIn(
            "Item WA130 given to Hero",
            chat_messages(cheater._handle_chat_command(b"/@put Hero WA130")),
        )
        self.assertEqual(
            chat_messages(
                cheater._handle_chat_command(b"/AgingSetting WA130 1 1")
            ),
            ["Access denied."],
        )
        self.assertEqual(
            chat_messages(
                cheater._handle_chat_command(b"/init_premiumitem 2")
            ),
            ["Access denied."],
        )

    def test_specific_and_itemdaysrevision_affect_gm_item_creation(self):
        import random

        from server.item_info import (
            ITEM_CREATE_TIME_OFFSET,
            ITEM_JOB_CODE_MASK_OFFSET,
            ITEM_PRICE_OFFSET,
            ITEM_STRENGTH_OFFSET,
        )

        protocol = self.make_protocol(level=120, job=1)
        protocol.rng = random.Random(0)
        result = protocol._handle_chat_command(b"/specific 2")
        self.assertEqual(
            chat_messages(result),
            ["Items specialized to class 2 for 1 minute"],
        )
        self.assertEqual(protocol.state.specific_job_code, 2)
        self.assertEqual(protocol.state.specific_job_expires, 1060)
        self.assertEqual(protocol._active_specific_job(), 2)
        result = protocol._handle_chat_command(b"/@get WA130")
        items = protocol.ground_items.snapshot((10, 20, 30), 100)
        data = items[-1].item
        self.assertEqual(
            struct.unpack_from("<I", data, ITEM_JOB_CODE_MASK_OFFSET)[0],
            0x1,
        )
        self.assertEqual(
            struct.unpack_from("<i", data, ITEM_PRICE_OFFSET)[0],
            4_200_000,
        )
        strength = struct.unpack_from("<i", data, ITEM_STRENGTH_OFFSET)[0]
        self.assertGreaterEqual(strength, 239)
        self.assertLessEqual(strength, 262)
        self.assertEqual(
            struct.unpack_from("<I", data, ITEM_CREATE_TIME_OFFSET)[0],
            1000,
        )
        self.now[0] = 1061
        self.assertEqual(protocol._active_specific_job(), 0)
        self.assertEqual(protocol.state.specific_job_code, 0)
        self.assertEqual(protocol.state.specific_job_expires, 0)
        self.assertEqual(
            chat_messages(protocol._handle_chat_command(b"/specific")),
            ["Usage: /specific <class code>"],
        )

        self.now[0] = 2000
        protocol.rng = random.Random(0)
        result = protocol._handle_chat_command(b"/itemdaysrevision 2")
        self.assertEqual(
            chat_messages(result),
            ["Item dates shifted by 2 days for 1 minute"],
        )
        self.assertEqual(protocol.state.item_time_adjust, 172800)
        self.assertEqual(protocol.state.item_time_adjust_expires, 2060)
        self.assertEqual(protocol._active_item_time_adjust(), 172800)
        before = len(protocol.ground_items)
        protocol._handle_chat_command(b"/@get DA302")
        armor = [
            item
            for item in protocol.ground_items.snapshot((10, 20, 30), 5000)
            if item.code == item_code_from_name("DA302")
        ][-1]
        self.assertEqual(
            struct.unpack_from(
                "<I", armor.item, ITEM_CREATE_TIME_OFFSET
            )[0],
            2000 + 172800,
        )
        protocol._handle_chat_command(b"/@get WA130")
        axe = [
            item
            for item in protocol.ground_items.snapshot((10, 20, 30), 5000)
            if item.code == item_code_from_name("WA130")
        ][-1]
        self.assertEqual(
            struct.unpack_from("<I", axe.item, ITEM_CREATE_TIME_OFFSET)[0],
            2000,
        )
        self.now[0] = 2061
        self.assertEqual(protocol._active_item_time_adjust(), 0)
        self.assertEqual(protocol.state.item_time_adjust, 0)
        self.assertEqual(
            chat_messages(protocol._handle_chat_command(b"/itemdaysrevision nope")),
            ["Usage: /itemdaysrevision <days>"],
        )
        self.assertGreaterEqual(len(protocol.ground_items), before)

        result = protocol._handle_chat_command(b"/itemdaysrevision -1")
        self.assertEqual(
            chat_messages(result),
            ["Item dates shifted by -1 days for 1 minute"],
        )
        self.assertEqual(protocol.state.item_time_adjust, -86400)
        player = self.make_protocol(
            7, "Hero", "player", hub=None
        )
        self.assertEqual(
            chat_messages(player._handle_chat_command(b"/specific 1")),
            ["Items specialized to class 1 for 1 minute"],
        )
        self.assertEqual(player.state.specific_job_code, 1)
        self.assertEqual(
            chat_messages(
                player._handle_chat_command(b"/itemdaysrevision 1")
            ),
            ["Item dates shifted by 1 days for 1 minute"],
        )
        self.assertEqual(player.state.item_time_adjust, 86400)


if __name__ == "__main__":
    unittest.main()
