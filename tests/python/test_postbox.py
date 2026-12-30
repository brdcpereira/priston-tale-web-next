import struct
import unittest

from server import postbox
from server import protocol as p
from tests.python.test_gm_commands import GmCommandTests


class PostboxTests(GmCommandTests):
    def test_offer_then_delivery_once(self):
        game = self.make_protocol()
        root, account, name = game.storage.data_root, game.state.account, game.state.character
        postbox.add(root, account, "Someone", "WA130")
        self.assertEqual(game._post_offer(), [])
        postbox.add(root, account, "*", "WA130", message="Shop order")
        offer = game._post_offer()[0]
        code = struct.unpack_from("<I", offer, 168)[0]
        self.assertEqual(offer[40:50], b"Shop order")
        self.assertEqual((len(offer), struct.unpack_from("<I", offer, 192)[0]), (200, 0))
        accept = p.pack_command(p.SM_TRANSCODE_ITEM_EXPRESS, wparam=code)
        delivery = game.handle_packet(accept)[0]
        self.assertEqual(len(delivery), 200 + 532)
        self.assertEqual(struct.unpack_from("<I", delivery, 200 + 24)[0], code)
        self.assertEqual(postbox.pending(root, account, name), [])
        self.assertEqual(game.handle_packet(accept), [])

    def test_money_line_pays_the_amount(self):
        game = self.make_protocol()
        root, account = game.storage.data_root, game.state.account
        postbox.add(root, account, "*", "MONEY", 1_000_000)
        offer = game._post_offer()[0]
        code = struct.unpack_from("<I", offer, 168)[0]
        self.assertEqual(struct.unpack_from("<I", offer, 172)[0], 1_000_000)
        before = game.state.character_money
        accept = p.pack_command(p.SM_TRANSCODE_ITEM_EXPRESS, wparam=code)
        delivery = game.handle_packet(accept)[0]
        self.assertEqual(struct.unpack_from("<i", delivery, 200 + 204)[0], 1_000_000)
        self.assertEqual(game.state.character_money, before + 1_000_000)

    def test_next_offer_follows_and_delivered_item_can_be_dropped(self):
        game = self.make_protocol()
        root, account = game.storage.data_root, game.state.account
        postbox.add(root, account, "*", "WA130")
        postbox.add(root, account, "*", "WA130")
        code = struct.unpack_from("<I", game._post_offer()[0], 168)[0]
        accept = p.pack_command(p.SM_TRANSCODE_ITEM_EXPRESS, wparam=code)
        delivery, offer = game.handle_packet(accept)
        self.assertEqual(struct.unpack_from("<I", offer, 168)[0], code)
        head, checksum = (struct.unpack_from("<I", delivery, 200 + at)[0] for at in (4, 16))
        ask = struct.pack("<2i8I", 40, p.SM_TRANSCODE_SAVETHROWITEM2, head, code, checksum, 0, 1, 2, 3, 4)
        self.assertEqual(game.handle_packet(ask), [ask[:24] + bytes(16)])
        unknown = ask[:12] + bytes(4) + ask[16:]
        self.assertEqual(game.handle_packet(unknown), [])


# only the new test: the inherited GM tests already run in their own module
for _name in [n for n in dir(GmCommandTests) if n.startswith("test_")]:
    setattr(PostboxTests, _name, None)
del GmCommandTests

if __name__ == "__main__":
    unittest.main()
