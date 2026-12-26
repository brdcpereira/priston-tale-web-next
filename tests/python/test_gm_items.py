from __future__ import annotations

import random
import unittest

from server.gm_items import (
    DECK_NEW_GEAR_CODES,
    DECK_WEAPON_FAMILIES,
    GM_SET_EFFECTS,
    PREMIUM_ITEM_NAMES,
    deck_is_new_gear,
    deck_item_ordinal,
    pick_deck_item,
    select_deck,
    select_set_effect,
    weapon_is_two_handed,
)
from server.item_info import (
    ITEM_AGING_NUM_OFFSET,
    ITEM_ATTACK_RATING_OFFSET,
    ITEM_CODE_OFFSET,
    ITEM_DAMAGE_OFFSET,
    ITEM_DEFENCE_OFFSET,
    ITEM_LEVEL_OFFSET,
    item_checksum,
)
from server.item_requirements import (
    DEFAULT_OPEN_ITEM_ROOT,
    ItemRequirementCatalog,
    can_class_use_weapon,
)


def head_sequence(start: int = 5000):
    current = start

    def next_head() -> int:
        nonlocal current
        value = current
        current += 1
        return value

    return next_head


class GmItemCatalogTests(unittest.TestCase):
    def setUp(self):
        self.catalog = ItemRequirementCatalog(DEFAULT_OPEN_ITEM_ROOT)

    def test_deck_ordinal_and_new_gear_rule(self):
        axe = self.catalog.find("WA130")
        armor = self.catalog.find("DA302")
        bow = self.catalog.get(0x01061F00)  # WS131, new gear past +30
        assert axe is not None and armor is not None and bow is not None
        self.assertEqual(deck_item_ordinal(axe), 30)
        self.assertEqual(deck_item_ordinal(armor), 2)
        self.assertEqual(deck_item_ordinal(bow), 31)
        self.assertFalse(deck_is_new_gear(axe))
        self.assertTrue(deck_is_new_gear(bow))
        self.assertIn("WS131", DECK_NEW_GEAR_CODES)
        self.assertTrue(weapon_is_two_handed(axe))
        self.assertFalse(weapon_is_two_handed(self.catalog.find("WC129")))  # type: ignore[arg-type]
        self.assertEqual(DECK_WEAPON_FAMILIES[1], 0x01010000)
        self.assertEqual(DECK_WEAPON_FAMILIES[11], 0x010B0000)

    def test_pick_deck_item_skips_unique_and_unusable_weapons(self):
        dagger = pick_deck_item(
            self.catalog,
            0x010A0000,
            120,
            1,
            new_head=head_sequence(),
        )
        self.assertIsNone(dagger)
        assassin = pick_deck_item(
            self.catalog,
            0x010A0000,
            120,
            9,
            new_head=head_sequence(),
        )
        self.assertIsNotNone(assassin)
        assert assassin is not None
        self.assertEqual(assassin.requirement.code_name, "WD129")
        self.assertTrue(
            can_class_use_weapon(9, assassin.requirement.code)
        )

    def test_select_deck_fighter_equips_best_gear_and_aging(self):
        selection = select_deck(
            self.catalog,
            120,
            1,
            aging=0,
            new_head=head_sequence(),
            rng=random.Random(1),
        )
        codes = [item.requirement.code_name for item in selection.items]
        self.assertEqual(
            codes,
            [
                "WA130",
                "DA302",
                "DB128",
                "DG128",
                "OA252",
                "OA129",
                "OS119",
                "OR129",
                "OR129",
            ],
        )
        self.assertEqual(selection.mask, 0x0BFE)
        weapon = selection.items[0]
        data = weapon.data
        self.assertEqual(
            struct_unpack_i(data, ITEM_LEVEL_OFFSET), 120
        )
        self.assertEqual(
            struct_unpack_h(data, ITEM_AGING_NUM_OFFSET), 0
        )
        self.assertEqual(
            struct_unpack_short_pair(data, ITEM_DAMAGE_OFFSET),
            (132, 144),
        )
        self.assertEqual(
            struct_unpack_i(data, ITEM_ATTACK_RATING_OFFSET), 270
        )
        self.assertEqual(
            struct_unpack_i(data, ITEM_CODE_OFFSET), 0x01011E00
        )
        self.assertEqual(
            struct_unpack_i(data, 16), item_checksum(data, 5000)
        )
        armor = selection.items[1].data
        self.assertEqual(
            struct_unpack_i(armor, ITEM_DEFENCE_OFFSET), 625
        )

        aged = select_deck(
            self.catalog,
            120,
            1,
            aging=10,
            new_head=head_sequence(6000),
            rng=random.Random(1),
        )
        aged_weapon = aged.items[0].data
        self.assertEqual(
            struct_unpack_h(aged_weapon, ITEM_AGING_NUM_OFFSET), 10
        )
        self.assertEqual(
            struct_unpack_i(aged_weapon, ITEM_LEVEL_OFFSET), 120
        )
        self.assertEqual(
            struct_unpack_short_pair(aged_weapon, ITEM_DAMAGE_OFFSET),
            (143, 155),
        )
        self.assertEqual(
            struct_unpack_i(aged_weapon, ITEM_ATTACK_RATING_OFFSET), 370
        )

    def test_select_deck_caster_and_shield_jobs(self):
        caster = select_deck(
            self.catalog,
            120,
            7,
            new_head=head_sequence(7000),
        )
        caster_codes = [
            item.requirement.code_name for item in caster.items
        ]
        self.assertEqual(caster_codes[0], "WM130")
        self.assertEqual(caster_codes[1], "DA402")
        self.assertNotIn("DA302", caster_codes)
        self.assertEqual(caster.mask, 0x0BFE)
        self.assertTrue(
            weapon_is_two_handed(caster.items[0].requirement)
        )

        archer = select_deck(
            self.catalog,
            120,
            3,
            new_head=head_sequence(7200),
        )
        archer_codes = [
            item.requirement.code_name for item in archer.items
        ]
        self.assertEqual(archer_codes[0], "WS131")
        self.assertFalse(
            any(code.startswith("DS") for code in archer_codes)
        )
        self.assertEqual(archer.mask, 0x0BFE)

        mechanic = select_deck(
            self.catalog,
            120,
            2,
            new_head=head_sequence(7400),
        )
        mechanic_codes = [
            item.requirement.code_name for item in mechanic.items
        ]
        self.assertEqual(mechanic_codes[0], "WC129")
        self.assertTrue(
            any(code.startswith("DS") for code in mechanic_codes[1:3])
        )
        self.assertEqual(mechanic.mask, 0x0BFE)

    def test_select_set_effect_matches_class_and_items(self):
        summon = select_set_effect(
            self.catalog,
            1,
            1,
            new_head=head_sequence(8000),
        )
        self.assertEqual(
            [item.requirement.code_name for item in summon],
            ["DA302", "WA130"],
        )
        self.assertEqual(
            struct_unpack_short_pair(summon[1].data, ITEM_DAMAGE_OFFSET),
            (132, 144),
        )

        caster = select_set_effect(
            self.catalog,
            1,
            7,
            new_head=head_sequence(8100),
        )
        self.assertEqual(
            [item.requirement.code_name for item in caster],
            ["DA402", "WM131"],
        )

        gloves = select_set_effect(
            self.catalog,
            2,
            1,
            new_head=head_sequence(8200),
        )
        self.assertEqual(
            [item.requirement.code_name for item in gloves],
            ["DG128", "DB128", "OA228"],
        )

        jewels = select_set_effect(
            self.catalog,
            13,
            1,
            new_head=head_sequence(8300),
        )
        self.assertEqual(
            [item.requirement.code_name for item in jewels],
            ["OA129", "OR129", "OR129"],
        )
        heads = [struct_unpack_i(item.data, 4) for item in jewels]
        self.assertEqual(len(set(heads)), 3)
        self.assertEqual(len(GM_SET_EFFECTS), 14)
        self.assertEqual(PREMIUM_ITEM_NAMES[2], "EXP Potion")
        with self.assertRaises(ValueError):
            select_set_effect(
                self.catalog,
                0,
                1,
                new_head=head_sequence(),
            )
        with self.assertRaises(ValueError):
            select_set_effect(
                self.catalog,
                len(GM_SET_EFFECTS) + 1,
                1,
                new_head=head_sequence(),
            )

    def test_select_deck_applies_class_specialisation(self):
        selection = select_deck(
            self.catalog,
            120,
            1,
            new_head=head_sequence(9000),
        )
        data = selection.items[0].data
        self.assertEqual(
            struct_unpack_i(data, 244), 0x2
        )
        self.assertEqual(struct_unpack_i(data, 64), 4_200_000)
        self.assertEqual(struct_unpack_i(data, 172), 250)
        self.assertEqual(
            struct_unpack_short_pair(data, 324), (0, 7)
        )
        self.assertEqual(struct_unpack_i(data, 320), 3)
        self.assertEqual(struct_unpack_i(data, 268), 4)
        armor = selection.items[1].data
        self.assertEqual(struct_unpack_i(armor, 244), 0x2)
        self.assertEqual(struct_unpack_i(armor, 64), 2_760_000)
        self.assertEqual(struct_unpack_i(armor, 172), 281)
        self.assertEqual(struct_unpack_i(armor, 252), 74)


def struct_unpack_i(data: bytes, offset: int) -> int:
    import struct

    return struct.unpack_from("<i", data, offset)[0]


def struct_unpack_h(data: bytes, offset: int) -> int:
    import struct

    return struct.unpack_from("<h", data, offset)[0]


def struct_unpack_short_pair(data: bytes, offset: int) -> tuple[int, int]:
    import struct

    return struct.unpack_from("<2h", data, offset)


if __name__ == "__main__":
    unittest.main()
