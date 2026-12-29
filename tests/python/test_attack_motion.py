import struct
import tempfile
import unittest
from pathlib import Path

from server.protocol import parse_play_data
from server.world import attack_motions, pack_attack_motion


class AttackMotionTest(unittest.TestCase):
    def test_reads_attack_motions_from_model(self) -> None:
        data = bytearray(396 + 512 * 172)
        for index, state in ((10, 0x50), (12, 0x100), (15, 0x100)):
            struct.pack_into("<I", data, 396 + index * 172, state)
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "char" / "Monster"
            folder.mkdir(parents=True)
            (folder / "Imp.inx").write_bytes(data)
            self.assertEqual(
                attack_motions("char\\monster\\imp.INI", Path(root)), (12, 15)
            )
            self.assertEqual(attack_motions("char\\none.ini", Path(root)), ())

    def test_packet_carries_motion_index(self) -> None:
        packet = pack_attack_motion(7, 1, (10, 20, 30), (0, 90, 0), 12, 50, 99)
        size, _, count, _ = struct.unpack_from("<iiiI", packet)
        self.assertEqual((size, count), (len(packet), 1))
        parsed = parse_play_data(packet[16:-24])
        self.assertEqual([b.angle[3] for b in parsed.buffs], [12, 12])


if __name__ == "__main__":
    unittest.main()

