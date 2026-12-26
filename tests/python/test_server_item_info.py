from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p
from server.compression import decode_compress, encode_compress
from server.item_info import (
    ITEM_ABSORB_OFFSET,
    ITEM_AGING_NUM_OFFSET,
    ITEM_ATTACK_RATING_OFFSET,
    ITEM_ATTACK_SPEED_OFFSET,
    ITEM_BLOCK_OFFSET,
    ITEM_CODE_OFFSET,
    ITEM_CRITICAL_OFFSET,
    ITEM_DAMAGE_OFFSET,
    ITEM_DEFENCE_OFFSET,
    ITEM_DURABILITY_CURRENT_OFFSET,
    ITEM_INFO_SIZE,
    ITEM_KIND_AGING,
    ITEM_KIND_CODE_OFFSET,
    ITEM_LEVEL_OFFSET,
    ITEM_RESISTANCE_OFFSET,
    ITEM_STRENGTH_OFFSET,
    ITEM_TALENT_OFFSET,
    ItemInfo,
    age_item_info,
    item_checksum,
    item_info_from_requirement,
    sell_price,
)
from server.item_requirements import (
    DEFAULT_OPEN_ITEM_ROOT,
    ItemRequirementCatalog,
)


class CompressionTests(unittest.TestCase):
    def test_roundtrip(self):
        samples = (
            b"",
            b"\x00" * 300,
            bytes(range(256)),
            b"A" * 200,
            b"abc\x00\x00def" * 50,
        )
        for sample in samples:
            encoded = encode_compress(sample)
            decoded, used = decode_compress(encoded)
            self.assertEqual(decoded, sample)
            self.assertEqual(used, len(encoded))

    def test_dest_size_and_errors(self):
        encoded = encode_compress(bytes(range(256)), dest_size=20)
        self.assertLessEqual(len(encoded), 20)
        decoded, _ = decode_compress(encoded)
        self.assertEqual(decoded, bytes(range(256))[: len(decoded)])
        with self.assertRaises(ValueError):
            decode_compress(b"")
        with self.assertRaises(ValueError):
            decode_compress(struct.pack("<i", 100) + b"x")


class ItemInfoTests(unittest.TestCase):
    def test_layout_and_checksum_match_client(self):
        info = ItemInfo()
        self.assertEqual(len(info.to_bytes()), ITEM_INFO_SIZE)
        info.set_code(0x04030100)
        info.set_name("Mini Stamina Potion")
        info.set(60, "<i", 4)
        info.set(64, "<i", 100)
        info.set(100, "<2h", 1, 2)
        info.set(120, "<f", 3.5)
        info.set(124, "<i", 10)
        info.set(128, "<f", 2.5)
        info.set(108, "<i", 5)
        info.set(112, "<i", 20)
        info.set(116, "<i", 3)
        info.set(132, "<f", 1.25)
        info.set(136, "<i", 3)
        info.set(140, "<f", 1.5)
        info.set(144, "<f", 2.5)
        info.set(148, "<f", 3.5)
        info.set(152, "<f", 4.5)
        info.set(156, "<f", 50.0)
        info.set(160, "<f", 40.0)
        info.set(164, "<f", 30.0)
        info.set(168, "<i", 10)
        info.set(172, "<i", 11)
        info.set(176, "<i", 12)
        info.set(180, "<i", 13)
        info.set(184, "<i", 14)
        info.set(188, "<i", 15)
        info.set(192, "<2h", 16, 17)
        info.set(196, "<2h", 18, 19)
        info.set(200, "<2h", 20, 21)
        info.set(244, "<I", 0x1234)
        checksum = info.seal(12345)
        self.assertEqual(checksum, 12347643)
        self.assertEqual(
            checksum, item_checksum(info.to_bytes(), 12345)
        )
        data = info.to_bytes()
        self.assertEqual(struct.unpack_from("<I", data, 0)[0], ITEM_INFO_SIZE)
        self.assertEqual(struct.unpack_from("<I", data, 4)[0], 12345)
        self.assertEqual(struct.unpack_from("<I", data, 8)[0], 12)
        self.assertEqual(struct.unpack_from("<I", data, 16)[0], checksum)

    def test_from_open_item_and_compression(self):
        catalog = ItemRequirementCatalog(DEFAULT_OPEN_ITEM_ROOT)
        requirement = catalog.get(0x04030100)
        self.assertIsNotNone(requirement)
        assert requirement is not None
        info = item_info_from_requirement(requirement, head=99)
        data = info.to_bytes()
        self.assertEqual(struct.unpack_from("<I", data, 24)[0], 0x04030100)
        self.assertEqual(
            data[28:60].split(b"\x00", 1)[0], b"Mini Stamina Potion"
        )
        self.assertEqual(struct.unpack_from("<2h", data, 200), (60, 60))
        decoded, _ = decode_compress(info.compressed())
        self.assertEqual(decoded, data)


class ShopItemListTests(unittest.TestCase):
    def test_buy_shop_item_roundtrip(self):
        catalog = ItemRequirementCatalog(DEFAULT_OPEN_ITEM_ROOT)
        requirement = catalog.get(0x04030100)
        self.assertIsNotNone(requirement)
        assert requirement is not None
        info = item_info_from_requirement(requirement, head=777)
        s_item = bytearray(788)
        offset = p.BUY_SHOP_ITEM_INFO_OFFSET - 8
        s_item[offset:] = info.to_bytes()
        packet = p.pack_buy_shop_item(bytes(s_item), 4)
        parsed = p.parse_buy_shop_item(packet)
        self.assertEqual(parsed.size, 800)
        self.assertEqual(parsed.code, p.SM_TRANSCODE_SHOPTITEM)
        self.assertEqual(parsed.s_item, bytes(s_item))
        self.assertEqual(parsed.item_code, 0x04030100)
        self.assertEqual(parsed.item_head, 777)
        self.assertEqual(parsed.item_checksum, info.seal(777))
        self.assertEqual(parsed.item_price, requirement.price)
        self.assertEqual(parsed.item_count, 4)
        with self.assertRaises(p.ProtocolError):
            p.parse_buy_shop_item(packet[:100])
        with self.assertRaises(ValueError):
            p.pack_buy_shop_item(b"short", 1)

    def test_sell_shop_item_roundtrip(self):
        catalog = ItemRequirementCatalog(DEFAULT_OPEN_ITEM_ROOT)
        requirement = catalog.get(0x01010100)
        self.assertIsNotNone(requirement)
        assert requirement is not None
        info = item_info_from_requirement(requirement, head=321)
        info.set(20, "<2h", 50, 100)
        packet = p.pack_sell_shop_item(
            info.to_bytes(), item_count=1, money=900
        )
        parsed = p.parse_sell_shop_item(packet)
        self.assertEqual(parsed.size, 568)
        self.assertEqual(parsed.code, p.SM_TRANSCODE_SHOP_SELLITEM)
        self.assertEqual(parsed.item, info.to_bytes())
        self.assertEqual(parsed.item_code, 0x01010100)
        self.assertEqual(parsed.item_head, 321)
        self.assertEqual(parsed.item_checksum, info.seal(321))
        self.assertEqual(parsed.item_price, requirement.price)
        self.assertEqual(parsed.item_durability, (50, 100))
        self.assertEqual((parsed.item_count, parsed.money), (1, 900))
        with self.assertRaises(p.ProtocolError):
            p.parse_sell_shop_item(packet[:100])
        with self.assertRaises(ValueError):
            p.pack_sell_shop_item(b"short")

    def test_sell_price_matches_client_formula(self):
        self.assertEqual(sell_price(100, 0, 0), 25)
        self.assertEqual(sell_price(100, 100, 100), 25)
        self.assertEqual(sell_price(100, 50, 100), 15)
        self.assertEqual(sell_price(100, 200, 100), 25)
        self.assertEqual(sell_price(3, 50, 100), 0)

    def test_pack_shop_item_list(self):
        catalog = ItemRequirementCatalog(DEFAULT_OPEN_ITEM_ROOT)
        first_requirement = catalog.get(0x04030100)
        second_requirement = catalog.get(0x04020100)
        self.assertIsNotNone(first_requirement)
        self.assertIsNotNone(second_requirement)
        assert first_requirement is not None
        assert second_requirement is not None
        first = item_info_from_requirement(first_requirement, head=1)
        second = item_info_from_requirement(second_requirement, head=2)
        blobs = (first.compressed(), second.compressed())
        packet = p.pack_shop_item_list(blobs, item_kind=1)
        size, code, kind, count, *extra = struct.unpack_from(
            "<8i", packet, 0
        )
        self.assertEqual(size, len(packet))
        self.assertEqual(code, p.SM_TRANSCODE_SHOP_ITEMLIST)
        self.assertEqual((kind, count, extra), (1, 2, [0, 0, 0, 0]))
        offset = 32
        for blob, expected in zip(blobs, (first, second)):
            decoded, used = decode_compress(packet[offset:])
            self.assertEqual(decoded, expected.to_bytes())
            offset += used


class ItemGenerationTests(unittest.TestCase):
    def setUp(self):
        self.catalog = ItemRequirementCatalog(DEFAULT_OPEN_ITEM_ROOT)

    def test_catalog_finds_new_gear_names_and_parses_stats(self):
        armor = self.catalog.find("DA302")
        self.assertIsNotNone(armor)
        assert armor is not None
        self.assertEqual(armor.code, 0x02017500)
        self.assertEqual(armor.code_name, "DA302")
        self.assertEqual(armor.name, "Verus  Armor")
        self.assertEqual(armor.local_name, "베루스 아머")
        self.assertEqual(armor.level, 120)
        self.assertEqual(armor.strength, 256)
        self.assertEqual(armor.talent, 95)
        self.assertEqual(armor.durability, (180, 210))
        self.assertEqual(armor.defence, (605, 625))
        self.assertAlmostEqual(armor.absorb[0], 39.9, places=3)
        self.assertAlmostEqual(armor.absorb[1], 40.299, places=3)
        self.assertEqual(armor.resistances[0:2], (11, 17))
        self.assertEqual(armor.resistances[2:4], (0, 0))
        self.assertFalse(armor.unique)

        axe = self.catalog.find("Verus Axe")
        self.assertIsNotNone(axe)
        assert axe is not None
        self.assertEqual(axe.code_name, "WA130")
        self.assertEqual(axe.code, 0x01011E00)
        self.assertEqual(axe.damage, (129, 132, 141, 144))
        self.assertEqual(axe.durability, (146, 175))
        self.assertEqual(axe.attack_rating, (260, 270))
        self.assertEqual(axe.attack_speed, 8)
        self.assertEqual(axe.critical_hit, 22)
        self.assertEqual(axe.block_rating, (13.0, 13.0))
        self.assertEqual(axe.strength, 228)
        self.assertEqual(axe.talent, 100)
        self.assertEqual((axe.price, axe.weight), (3500000, 116))
        self.assertEqual(
            self.catalog.find("0x1011e00").code_name, "WA130"
        )
        self.assertEqual(
            self.catalog.find("wa130").code_name, "WA130"
        )
        self.assertIsNone(self.catalog.find("Not An Item"))

    def test_catalog_unique_items_and_all_requirements(self):
        unique = self.catalog.find("Royal Suit")
        self.assertIsNotNone(unique)
        assert unique is not None
        self.assertTrue(unique.unique)
        self.assertEqual(unique.code_name, "DA111")
        self.assertFalse(
            self.catalog.find("Stone Axe").unique  # type: ignore[union-attr]
        )
        all_items = self.catalog.all_requirements()
        self.assertGreater(len(all_items), 1400)
        by_name = {item.code_name for item in all_items}
        self.assertIn("DA302", by_name)
        self.assertIn("WA130", by_name)

    def test_item_info_populates_stats_and_respects_rolls(self):
        armor = self.catalog.get(0x02017500)
        assert armor is not None
        best = item_info_from_requirement(
            armor, head=42, max_mode=True
        ).to_bytes()
        self.assertEqual(len(best), ITEM_INFO_SIZE)
        self.assertEqual(
            struct.unpack_from("<I", best, ITEM_CODE_OFFSET)[0],
            0x02017500,
        )
        self.assertEqual(
            struct.unpack_from("<2h", best, ITEM_DURABILITY_CURRENT_OFFSET),
            (210, 210),
        )
        self.assertEqual(
            struct.unpack_from("<i", best, ITEM_DEFENCE_OFFSET)[0], 625
        )
        self.assertAlmostEqual(
            struct.unpack_from("<f", best, ITEM_ABSORB_OFFSET)[0],
            40.299,
            places=2,
        )
        self.assertEqual(
            struct.unpack_from("<h", best, ITEM_RESISTANCE_OFFSET)[0],
            17,
        )
        self.assertEqual(
            struct.unpack_from("<I", best, 16)[0],
            item_checksum(best, 42),
        )

        worst = item_info_from_requirement(
            armor, head=43, max_mode=False
        ).to_bytes()
        self.assertEqual(
            struct.unpack_from("<2h", worst, ITEM_DURABILITY_CURRENT_OFFSET),
            (90, 180),
        )
        self.assertEqual(
            struct.unpack_from("<i", worst, ITEM_DEFENCE_OFFSET)[0], 605
        )
        self.assertAlmostEqual(
            struct.unpack_from("<f", worst, ITEM_ABSORB_OFFSET)[0],
            39.9,
            places=3,
        )

        import random

        first = item_info_from_requirement(
            armor, head=44, rng=random.Random(7)
        ).to_bytes()
        second = item_info_from_requirement(
            armor, head=44, rng=random.Random(7)
        ).to_bytes()
        self.assertEqual(first, second)
        current, maximum = struct.unpack_from(
            "<2h", first, ITEM_DURABILITY_CURRENT_OFFSET
        )
        self.assertGreaterEqual(maximum, 180)
        self.assertLessEqual(maximum, 210)
        self.assertGreaterEqual(current, maximum // 2)
        self.assertLessEqual(current, maximum)
        defence = struct.unpack_from("<i", first, ITEM_DEFENCE_OFFSET)[0]
        self.assertGreaterEqual(defence, 605)
        self.assertLessEqual(defence, 625)

        axe = self.catalog.get(0x01011E00)
        assert axe is not None
        axe_best = item_info_from_requirement(
            axe, head=45, max_mode=True
        ).to_bytes()
        self.assertEqual(
            struct.unpack_from("<2h", axe_best, ITEM_DAMAGE_OFFSET),
            (132, 144),
        )
        self.assertEqual(
            struct.unpack_from("<i", axe_best, ITEM_ATTACK_RATING_OFFSET)[0],
            270,
        )
        self.assertEqual(
            struct.unpack_from("<i", axe_best, ITEM_ATTACK_SPEED_OFFSET)[0],
            8,
        )
        self.assertEqual(
            struct.unpack_from("<i", axe_best, ITEM_CRITICAL_OFFSET)[0], 22
        )
        self.assertAlmostEqual(
            struct.unpack_from("<f", axe_best, ITEM_BLOCK_OFFSET)[0],
            13.0,
        )
        self.assertEqual(
            struct.unpack_from("<i", axe_best, ITEM_STRENGTH_OFFSET)[0],
            228,
        )
        self.assertEqual(
            struct.unpack_from("<i", axe_best, ITEM_TALENT_OFFSET)[0], 100
        )

    def test_item_aging_follows_legacy_weapon_and_armor_rules(self):
        axe = self.catalog.get(0x01011E00)
        armor = self.catalog.get(0x02017500)
        hat = self.catalog.get(0x08014600)
        assert axe is not None and armor is not None and hat is not None
        axe_data = item_info_from_requirement(
            axe, head=50, max_mode=True
        ).to_bytes()
        aged_ten = age_item_info(axe_data, 10)
        self.assertEqual(
            struct.unpack_from("<h", aged_ten, ITEM_AGING_NUM_OFFSET)[0],
            10,
        )
        self.assertEqual(
            struct.unpack_from("<I", aged_ten, ITEM_KIND_CODE_OFFSET)[0],
            ITEM_KIND_AGING,
        )
        self.assertEqual(
            struct.unpack_from("<2h", aged_ten, ITEM_DAMAGE_OFFSET),
            (143, 155),
        )
        self.assertEqual(
            struct.unpack_from("<i", aged_ten, ITEM_ATTACK_RATING_OFFSET)[0],
            370,
        )
        self.assertEqual(
            struct.unpack_from("<2h", aged_ten, ITEM_DURABILITY_CURRENT_OFFSET),
            (155, 155),
        )
        self.assertEqual(
            struct.unpack_from("<i", aged_ten, ITEM_LEVEL_OFFSET)[0], 125
        )
        self.assertEqual(
            struct.unpack_from("<I", aged_ten, 4)[0], 50
        )
        self.assertEqual(
            struct.unpack_from("<I", aged_ten, 16)[0],
            item_checksum(aged_ten, 50),
        )

        armor_data = item_info_from_requirement(
            armor, head=51, max_mode=True
        ).to_bytes()
        aged_one = age_item_info(armor_data, 1)
        self.assertEqual(
            struct.unpack_from("<i", aged_one, ITEM_DEFENCE_OFFSET)[0], 656
        )
        self.assertAlmostEqual(
            struct.unpack_from("<f", aged_one, ITEM_ABSORB_OFFSET)[0],
            40.799,
            places=2,
        )
        self.assertEqual(
            struct.unpack_from("<2h", aged_one, ITEM_DURABILITY_CURRENT_OFFSET),
            (207, 207),
        )
        self.assertEqual(
            struct.unpack_from("<i", aged_one, ITEM_LEVEL_OFFSET)[0], 120
        )
        aged_two = age_item_info(armor_data, 2)
        self.assertEqual(
            struct.unpack_from("<i", aged_two, ITEM_DEFENCE_OFFSET)[0], 688
        )
        self.assertAlmostEqual(
            struct.unpack_from("<f", aged_two, ITEM_ABSORB_OFFSET)[0],
            41.299,
            places=2,
        )
        self.assertEqual(
            struct.unpack_from("<i", aged_two, ITEM_LEVEL_OFFSET)[0], 121
        )

        hat_data = item_info_from_requirement(
            hat, head=52, max_mode=True
        ).to_bytes()
        aged_hat = age_item_info(hat_data, 5)
        self.assertEqual(
            struct.unpack_from("<I", aged_hat, ITEM_KIND_CODE_OFFSET)[0],
            ITEM_KIND_AGING,
        )
        self.assertEqual(
            struct.unpack_from("<h", aged_hat, ITEM_AGING_NUM_OFFSET)[0], 0
        )
        zero = age_item_info(axe_data, 0)
        self.assertEqual(
            struct.unpack_from("<I", zero, ITEM_KIND_CODE_OFFSET)[0],
            ITEM_KIND_AGING,
        )
        self.assertEqual(
            struct.unpack_from("<i", zero, ITEM_LEVEL_OFFSET)[0], 120
        )
        with self.assertRaises(ValueError):
            age_item_info(axe_data, -1)
        with self.assertRaises(ValueError):
            age_item_info(axe_data[:100], 1)

    def test_item_specialisation_job_mask_stats_and_revisions(self):
        import random
        import struct

        from server.item_info import (
            ITEM_JOB_ADD_ABSORB_OFFSET,
            ITEM_JOB_ADD_CRITICAL_OFFSET,
            ITEM_JOB_ADD_DEFENCE_OFFSET,
            ITEM_JOB_CODE_MASK_OFFSET,
            ITEM_JOB_LEVEL_ATTACK_RATING_OFFSET,
            ITEM_JOB_LEVEL_DAMAGE_OFFSET,
            ITEM_LEVEL_OFFSET,
            ITEM_PRICE_OFFSET,
            ITEM_STRENGTH_OFFSET,
        )

        axe = self.catalog.find("WA130")
        assert axe is not None
        self.assertEqual(axe.job_mask, 0x2)
        self.assertEqual(axe.random_job_masks, (0x1, 0x4))
        self.assertEqual(axe.special_damage, (0, 7))
        self.assertEqual(axe.special_attack_rating, (1, 3))
        self.assertEqual(axe.special_critical_hit, 4)

        fighter = item_info_from_requirement(
            axe, head=60, max_mode=True, job_code=1
        ).to_bytes()
        self.assertEqual(
            struct.unpack_from(
                "<I", fighter, ITEM_JOB_CODE_MASK_OFFSET
            )[0],
            0x2,
        )
        self.assertEqual(
            struct.unpack_from("<i", fighter, ITEM_PRICE_OFFSET)[0],
            4_200_000,
        )
        self.assertEqual(
            struct.unpack_from("<i", fighter, ITEM_STRENGTH_OFFSET)[0],
            250,
        )
        self.assertEqual(
            struct.unpack_from(
                "<i", fighter, ITEM_JOB_LEVEL_ATTACK_RATING_OFFSET
            )[0],
            3,
        )
        self.assertEqual(
            struct.unpack_from("<2h", fighter, ITEM_JOB_LEVEL_DAMAGE_OFFSET),
            (0, 7),
        )
        self.assertEqual(
            struct.unpack_from(
                "<i", fighter, ITEM_JOB_ADD_CRITICAL_OFFSET
            )[0],
            4,
        )
        self.assertEqual(
            struct.unpack_from("<2h", fighter, ITEM_DAMAGE_OFFSET),
            (132, 144),
        )
        self.assertEqual(
            struct.unpack_from("<i", fighter, ITEM_LEVEL_OFFSET)[0], 120
        )
        self.assertEqual(
            struct.unpack_from("<I", fighter, 16)[0],
            item_checksum(fighter, 60),
        )

        mechanic = item_info_from_requirement(
            axe, head=61, max_mode=True, job_code=2
        ).to_bytes()
        self.assertEqual(
            struct.unpack_from(
                "<I", mechanic, ITEM_JOB_CODE_MASK_OFFSET
            )[0],
            0x1,
        )
        self.assertEqual(
            struct.unpack_from("<i", mechanic, ITEM_STRENGTH_OFFSET)[0],
            239,
        )

        archer = item_info_from_requirement(
            axe, head=62, max_mode=True, job_code=3
        ).to_bytes()
        self.assertEqual(
            struct.unpack_from("<I", archer, ITEM_JOB_CODE_MASK_OFFSET)[0],
            0x2,
        )
        self.assertEqual(
            struct.unpack_from("<i", archer, ITEM_PRICE_OFFSET)[0],
            3_500_000,
        )
        self.assertEqual(
            struct.unpack_from(
                "<i", archer, ITEM_JOB_LEVEL_ATTACK_RATING_OFFSET
            )[0],
            0,
        )

        armor = self.catalog.find("DA302")
        assert armor is not None
        self.assertEqual(armor.job_mask, 0)
        self.assertEqual(armor.special_defence, (62, 74))
        self.assertAlmostEqual(armor.special_absorb[0], 1.8, places=3)
        self.assertAlmostEqual(armor.special_absorb[1], 2.299, places=3)
        armored_fighter = item_info_from_requirement(
            armor, head=63, max_mode=True, job_code=1
        ).to_bytes()
        self.assertEqual(
            struct.unpack_from(
                "<I", armored_fighter, ITEM_JOB_CODE_MASK_OFFSET
            )[0],
            0x2,
        )
        self.assertEqual(
            struct.unpack_from("<i", armored_fighter, ITEM_PRICE_OFFSET)[0],
            2_760_000,
        )
        self.assertEqual(
            struct.unpack_from(
                "<i", armored_fighter, ITEM_STRENGTH_OFFSET
            )[0],
            281,
        )
        self.assertEqual(
            struct.unpack_from(
                "<i", armored_fighter, ITEM_JOB_ADD_DEFENCE_OFFSET
            )[0],
            74,
        )
        self.assertAlmostEqual(
            struct.unpack_from(
                "<f", armored_fighter, ITEM_JOB_ADD_ABSORB_OFFSET
            )[0],
            2.299,
            places=2,
        )

        no_special = item_info_from_requirement(
            armor, head=64, rng=random.Random(0)
        ).to_bytes()
        self.assertEqual(
            struct.unpack_from(
                "<I", no_special, ITEM_JOB_CODE_MASK_OFFSET
            )[0],
            0,
        )
        self.assertEqual(
            struct.unpack_from("<i", no_special, ITEM_PRICE_OFFSET)[0],
            2_300_000,
        )

        rolled = item_info_from_requirement(
            armor, head=65, rng=random.Random(5)
        ).to_bytes()
        mask = struct.unpack_from(
            "<I", rolled, ITEM_JOB_CODE_MASK_OFFSET
        )[0]
        self.assertIn(mask, armor.random_job_masks)
        self.assertEqual(
            struct.unpack_from("<i", rolled, ITEM_PRICE_OFFSET)[0],
            2_760_000,
        )
        strength = struct.unpack_from(
            "<i", rolled, ITEM_STRENGTH_OFFSET
        )[0]
        self.assertTrue(192 <= strength <= 256)
        self.assertGreaterEqual(
            struct.unpack_from(
                "<i", rolled, ITEM_JOB_ADD_DEFENCE_OFFSET
            )[0],
            62,
        )

        created = item_info_from_requirement(
            axe, head=66, max_mode=True, created_at=1000 + 172800
        ).to_bytes()
        self.assertEqual(
            struct.unpack_from("<I", created, 492)[0], 1000 + 172800
        )
        self.assertEqual(
            struct.unpack_from("<I", created, 16)[0],
            item_checksum(created, 66),
        )


if __name__ == "__main__":
    unittest.main()
