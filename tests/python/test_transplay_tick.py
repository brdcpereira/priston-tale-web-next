"""The web client only sends TRANSPLAYDATA: monsters must still attack."""
import unittest
from unittest import mock

from tests.python import test_premium_buffs as base
from tests.python import test_server_session as session_tests


class Tests(unittest.TestCase):
    setUp = base.PremiumBuffSessionTests.setUp
    tearDown = base.PremiumBuffSessionTests.tearDown

    def test_transplay_runs_the_world_tick(self):
        self.protocol.state.in_world = True
        packet = session_tests.InGamePacketHandlerTests.play_data_packet()
        with mock.patch.object(self.protocol, "_tick_world") as tick:
            self.protocol.handle_packet(packet)
        tick.assert_called_once()
