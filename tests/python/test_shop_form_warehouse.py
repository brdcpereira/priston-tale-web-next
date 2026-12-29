"""Bought items pass the client's check; empty warehouse shows zero."""
import struct
import unittest

from server import session as s
from server.item_info import item_form_key, item_info_from_requirement
from server.item_requirements import ItemRequirement
from server.warehouse import pack_new_warehouse_packet


class Tests(unittest.TestCase):
    def test_sealed_item_has_form_key(self):
        info = item_info_from_requirement(
            ItemRequirement(code=0x01010100, code_name="WA101"), head=1234
        )
        data = info.to_bytes()
        key = struct.unpack_from("<I", data, 12)[0]
        self.assertNotEqual(key, 0)
        self.assertEqual(key, item_form_key(data))

    def test_new_warehouse_is_started_by_the_client(self):
        packet = pack_new_warehouse_packet()
        self.assertEqual(struct.unpack_from("<i", packet)[0], len(packet))
        self.assertEqual(struct.unpack_from("<i", packet, 44)[0], 0)

    def test_exp_guard_never_trips(self):
        for sparam in (0, -1, 1, -2**31, 2**31 - 1, 0x12345678):
            total = s.to_signed32((sparam ^ s._exp_guard(sparam)) & 0xFFFFFFFF)
            self.assertGreater(total + 1600000, 2_000_000_000)
            self.assertLess(total + 1600000, 2**31)


if __name__ == "__main__":
    unittest.main()
