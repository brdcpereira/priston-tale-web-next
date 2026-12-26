from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p
from server.config import ServerConfig
from server.session import GameProtocol
from server.storage import GameStorage
from server.world_hub import WorldHub


def char_info(name, serial):
    data = bytearray(p.SM_CHAR_INFO_SIZE)
    data[0:32] = p.encode_cstr(name, 32)
    struct.pack_into("<I", data, 160, serial)
    return bytes(data)


def whisper_text(packet):
    size, code, dw_ip, serial = struct.unpack_from("<iiII", packet, 0)
    assert size == len(packet)
    assert code == p.SM_TRANSCODE_WHISPERMESSAGE
    return dw_ip, serial, packet[16:].split(b"\x00", 1)[0]


class WhisperSessionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.storage = GameStorage(Path(self._tmp.name))
        self.hub = WorldHub()
        self.first = self.make_protocol(77, "Alpha")
        self.second = self.make_protocol(88, "Bravo")
        self.hub.drain()

    def tearDown(self):
        self._tmp.cleanup()

    def make_protocol(self, serial, name):
        protocol = GameProtocol(
            ServerConfig(),
            self.storage,
            world_hub=self.hub,
        )
        protocol.state.authenticated = True
        protocol.state.object_serial = serial
        self.hub.register(
            serial, name, char_info(name, serial), (serial, 0, serial)
        )
        return protocol

    def send(self, protocol, text):
        return protocol.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, text)
        )

    def test_whisper_delivers_private_messages(self):
        replies = self.send(self.first, b"/:Bravo hello there")
        self.assertEqual(len(replies), 1)
        self.assertEqual(
            whisper_text(replies[0]),
            (1, 0, b"To> Bravo: hello there"),
        )
        pending = self.hub.drain()
        self.assertEqual(set(pending), {88})
        self.assertEqual(
            whisper_text(pending[88][0]),
            (1, 0, b"From> Alpha: hello there"),
        )
        replies = self.send(self.first, b"/:bravo")
        self.assertEqual(
            whisper_text(replies[0]), (0, 0, b"Bravo is online.")
        )
        replies = self.send(self.first, b"/:Nobody hi")
        self.assertEqual(
            whisper_text(replies[0]), (0, 0, b"Nobody is not online.")
        )


if __name__ == "__main__":
    unittest.main()
