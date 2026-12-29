"""ADDEXP and PUTITEM leave the server the way the client decodes them."""
import struct
import unittest

from server import protocol as p
from server.app import PristonServer


def client_decode(data):  # DecodePacket, smwsock.cpp
    length = struct.unpack_from("<i", data)[0] - 8
    sequence = struct.unpack_from("<I", data, 8)[0]
    rolling = (sequence >> 4) + length
    near = ((sequence & 0xFFFF) + (sequence >> 16)) & 0xFF
    out = bytearray(struct.pack("<i", length))
    total = 0
    for index in range(4, length):
        coded = data[index + 8]
        plain = coded ^ (rolling & 0xFF) ^ near
        out.append(plain)
        rolling += index * (index >> 1)
        near = coded ^ 0x5E
        total += plain
    assert struct.unpack_from("<I", data, 4)[0] & 0xFFFF == total & 0xFFFF
    assert struct.unpack_from("<I", data, 4)[0] & 0xFFFF0000 == 0x80010000
    return bytes(out), sequence & 0xFFFF


class Writer:
    pass


class Tests(unittest.TestCase):
    def test_roundtrip_with_growing_count(self):
        writer = Writer()
        packet = p.pack_command(p.SM_TRANSCODE_ADDEXP, wparam=7, lparam=500)
        for expected in (1, 2, 3):
            self.assertEqual(
                client_decode(PristonServer._wire(writer, packet)),
                (packet, expected),
            )

    def test_other_packets_are_untouched(self):
        packet = p.pack_command(p.SM_TRANSCODE_CONNECTED)
        self.assertEqual(PristonServer._wire(Writer(), packet), packet)


if __name__ == "__main__":
    unittest.main()
