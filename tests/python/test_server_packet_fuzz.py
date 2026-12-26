from __future__ import annotations

import logging
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p  # noqa: E402
from server.config import ServerConfig  # noqa: E402
from server.party import PartyRegistry  # noqa: E402
from server.protocol import ProtocolError  # noqa: E402
from server.session import GameProtocol  # noqa: E402
from server.storage import GameStorage  # noqa: E402
from server.trade import TradeRegistry  # noqa: E402
from server.warehouse import SM_TRANSCODE_WAREHOUSE  # noqa: E402
from server.world_hub import WorldHub  # noqa: E402

CODES = (
    p.SM_TRANSCODE_ID_GETUSERINFO,
    p.SM_TRANSCODE_INSRECORDDATA,
    p.SM_TRANSCODE_DELRECORDDATA,
    p.SM_TRANSCODE_ISRECORDDATA,
    p.SM_TRANSCODE_GETRECORDDATA,
    p.SM_TRANSCODE_RECORDDATA,
    p.SM_TRANSCODE_PLAYERINFO,
    p.SM_TRANSCODE_POSITION,
    p.SM_TRANSCODE_CHATMESSAGE,
    p.SM_TRANSCODE_SHOPTITEM,
    p.SM_TRANSCODE_SHOP_SELLITEM,
    p.SM_TRANSCODE_TRADE_REQUST,
    p.SM_TRANSCODE_TRADE_ITEMKEY,
    SM_TRANSCODE_WAREHOUSE,
    p.SM_TRANSCODE_USEITEM_CODE,
    p.SM_TRANSCODE_CHECK_NETSTATE,
    p.SM_TRANSCODE_SET_OBJSERIAL,
    p.SM_TRANSCODE_INVEN_POSITION,
    p.SM_TRANSCODE_INVEN_POSITION2,
    p.SM_TRANSCODE_PARTY_JOIN,
    p.SM_TRANSCODE_PARTY_COMMAND,
    p.SM_TRANSCODE_CLAN_WEBREQ,
)
LENGTHS = (
    8, 9, 12, 16, 20, 32, 48, 64, 92, 100,
    264, 504, 548, 568, 788, 800,
)


class PacketFuzzTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.protocol = GameProtocol(
            ServerConfig(), GameStorage(Path(self._tmp.name))
        )
        logging.disable(logging.CRITICAL)

    def tearDown(self):
        logging.disable(logging.NOTSET)
        self._tmp.cleanup()

    def exercise(self, protocol: GameProtocol) -> None:
        for code in CODES:
            for length in LENGTHS:
                data = bytearray(length)
                struct.pack_into("<ii", data, 0, length, code)
                for index in range(8, length):
                    data[index] = (index * 37 + code) & 0xFF
                with self.subTest(code=hex(code), length=length):
                    try:
                        protocol.handle_packet(bytes(data))
                    except ProtocolError:
                        pass

    def test_malformed_packets_raise_only_protocol_error(self):
        self.exercise(self.protocol)

    def test_authenticated_malformed_packets_raise_only_protocol_error(self):
        storage = GameStorage(Path(self._tmp.name))
        storage.ensure_account("player")
        hub = WorldHub()
        protocol = GameProtocol(
            ServerConfig(),
            storage,
            world_hub=hub,
            party_registry=PartyRegistry(),
            trade_registry=TradeRegistry(),
        )
        protocol.state.authenticated = True
        protocol.state.account = "player"
        protocol.state.character = "Hero"
        protocol.state.object_serial = 0x1234
        hub.register(
            0x1234,
            "Hero",
            b"\x00" * p.SM_CHAR_INFO_SIZE,
            (0, 0, 0),
            owner=protocol._session_token,
        )
        self.exercise(protocol)


if __name__ == "__main__":
    unittest.main()
