"""A click coded by the web client (Damage.cpp) reaches the NPC."""
import struct
import unittest

from tests.python import test_premium_buffs as base
from server import protocol as p
from server.warehouse import SM_TRANSCODE_OPEN_WAREHOUSE
from server.world import NpcDefinition


def client_encode(packet):  # Web_EncodeDamagePacket with zero keys
    words = list(struct.unpack(f"<{len(packet) // 4}I", packet))
    code = words[1]
    acc = (code ^ (code << 7)) & 0xFFFFFFFF
    mix = code & 0xF5ABCF
    step = mix & 0x3C
    for i in range(2, len(words)):
        acc = (acc ^ words[i] ^ (mix << 6)) & 0xFFFFFFFF
        words[i] = acc
        mix = (2 * mix + step) & 0xFFFFFFFF
    return struct.pack(f"<{len(words)}I", *words)


class CodedClickTests(unittest.TestCase):
    setUp = base.PremiumBuffSessionTests.setUp
    tearDown = base.PremiumBuffSessionTests.tearDown
    attack_packet = base.PremiumBuffSessionTests.attack_packet

    def test_coded_click_opens_warehouse(self):
        raw = self.attack_packet(500, 1)
        coded = client_encode(raw)
        self.assertNotEqual(coded, raw)
        self.assertEqual(p.decode_damage_packet(coded), raw)
        self.hub.npc_world.spawn(
            NpcDefinition("Npc", "n.ini", warehouse=True), (5000, 0, 0), serial=500
        )
        self.protocol.state.damage_coded = True
        replies = self.protocol.handle_packet(coded)
        self.assertEqual(
            [struct.unpack_from("<i", r, 4)[0] for r in replies],
            [SM_TRANSCODE_OPEN_WAREHOUSE],
        )

    def test_modules_have_both_codes_and_key_offsets(self):
        first, second = p.pack_damage_modules()
        self.assertEqual(
            [struct.unpack_from("<i", m, 4)[0] for m in (first, second)],
            [0x50322F00, 0x50322EC0],
        )
        self.assertGreaterEqual(len(first), 8 + 32 + 0x23)


if __name__ == "__main__":
    unittest.main()
