"""The monster hit reaches the client in the form netplay.cpp checks."""
import struct
import unittest

from server import protocol as p


class Tests(unittest.TestCase):
    def test_layout_and_checksum(self):
        packet = p.pack_monster_attack(0x70000001, 5, (-2641664, 16934, -2757888), 15)
        (size, code, monster, player, x, y, z, state, reach, power, chk,
         rating, damage_chk) = struct.unpack("<iIII3i3iI4sI", packet)
        self.assertEqual((size, len(packet), code), (52, 52, 0x48470030))
        self.assertEqual((monster, player, x, y, z), (0x70000001, 5, -2641664, 16934, -2757888))
        self.assertEqual((state, power, rating), (0x80, 15, b"\0\0\0\0"))
        self.assertEqual(chk, (power * 2002 + x * y * z) % 2**32)
        # dm_GetDamgeChkSum_S2V (Damage.cpp)
        expected = (code + (x ^ y ^ z)) % 2**32
        expected ^= state + reach
        expected ^= (power << 5) % 2**32
        expected ^= chk ^ 0 ^ 0x80516809
        self.assertEqual(damage_chk, expected)


if __name__ == "__main__":
    unittest.main()
