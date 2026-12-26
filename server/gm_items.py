"""Real item generation for the legacy GM cheats.

Ported from OnSever.cpp (GmDeckOut, GmSetEffect, SetAgingItem) and
fileread.cpp (CreateDefItem).  Uses ItemRequirementCatalog/OpenItem data
instead of the old chat placeholders.
"""

from __future__ import annotations

import random
import struct
from dataclasses import dataclass
from typing import Callable

from .item_info import (
    ITEM_HEAD_OFFSET,
    ITEM_LEVEL_OFFSET,
    ItemInfo,
    age_item_info,
    item_info_from_requirement,
)
from .item_requirements import (
    ItemRequirement,
    ItemRequirementCatalog,
    can_class_use_weapon,
    item_code_from_name,
)

# From OnSever.cpp DeckWeaponFamily, keyed by JOBCODE_*.
DECK_WEAPON_FAMILIES = {
    1: 0x01010000,  # Fighter: axes
    2: 0x01020000,  # Mechanician: claws
    3: 0x01060000,  # Archer: bows
    4: 0x01050000,  # Pikeman: poles
    5: 0x01080000,  # Atalanta: throwing arms
    6: 0x01070000,  # Knight: swords
    7: 0x01040000,  # Magician: staves
    8: 0x01040000,  # Priestess: staves
    9: 0x010A0000,  # Assassin: daggers
    10: 0x01090000,  # Shaman: phantoms
    11: 0x010B0000,  # MartialArtist: vambraces
}
CASTER_JOBS = frozenset({7, 8, 10})
NO_OFFHAND_JOBS = frozenset({3, 9, 11})

FAMILY_ARMOR = 0x02010000
FAMILY_ROBE = 0x02050000
FAMILY_BOOTS = 0x02020000
FAMILY_GLOVES = 0x02030000
FAMILY_SHIELD = 0x02040000
FAMILY_AMULET = 0x03010000
FAMILY_ARMLET = 0x03020000
FAMILY_ORB = 0x03030000
FAMILY_RING = 0x03040000
FAMILY_SHELTOM = 0x02350000

# Inventory position mask bits (sinItem.h INVENTORY_POS_*).
POS_LHAND = 0x0002
POS_RHAND = 0x0004
POS_ARMOR = 0x0008
POS_BOOTS = 0x0010
POS_GLOVES = 0x0020
POS_LRING = 0x0040
POS_RRING = 0x0080
POS_SHELTOM = 0x0100
POS_AMULET = 0x0200
POS_ARMLET = 0x0800

# Names past the old "+30" deck rule in sinItem_NewGear.h.
DECK_NEW_GEAR_CODES = frozenset(
    """
    DB150 DB144 DB145 DB146 DB148 DG150 DG131 DG132 DG133 DG134 DG135 DG136
    DG137 DS131 DS138 DS139 OA144 OA251 OA252 OA238 OA239 OA240 OA241 OA242
    OA243 OR249 WA131 WA132 WA133 WA137 WA138 WA134 WA135 WA136 WC131 WC132
    WC136 WC137 WC133 WC134 WC135 WD131 WD132 WD136 WD137 WD133 WD134 WD135
    WH131 WH132 WH133 WH134 WH138 WH139 WH135 WH136 WH137 WM132 WM133 WM134
    WM138 WM139 WM135 WM136 WM137 WN131 WN132 WN136 WN137 WN133 WN134 WN135
    WP131 WP132 WP133 WP137 WP138 WP134 WP135 WP136 WS131 WS132 WS133 WS134
    WS138 WS139 WS135 WS136 WS137 WS231 WS232 WS233 WS234 WS235 WS236 WS240
    WS241 WS237 WS238 WS239 WT131 WT132 WT133 WT137 WT138 WT134 WT135 WT136
    WV131 WV132 WV133 WV134 WV135 WV136 WV137
    """.split()
)

# Weapon item codes whose class is ITEM_CLASS_WEAPON_TWO (sinItem.cpp and
# sinItem_NewGear.h); used for the GM_DECKOUT slot mask and off-hand choice.
DECK_TWO_HANDED_CODES = frozenset(
    """
    WA105 WA108 WA109 WA110 WA112 WA113 WA115 WH106 WH107 WH110 WH111 WH114
    WH115 WH116 WM104 WM105 WM108 WM109 WM110 WM112 WM114 WM116 WP104 WP105
    WP106 WP107 WP108 WP109 WP110 WP111 WP112 WP113 WP114 WP115 WP116 WS101
    WS104 WS105 WS106 WS107 WS108 WS110 WS111 WS112 WS113 WS114 WS115 WS116
    WS117 WS205 WS210 WS213 WS215 WS216 WS218 WA116 WA117 WA119 WA120 WA121
    WA122 WA123 WH118 WH119 WH121 WH122 WH123 WH124 WM118 WM119 WM121 WM123
    WM124 WP117 WP118 WP119 WP120 WP121 WP122 WP123 WP124 WS118 WS119 WS120
    WS121 WS122 WS123 WS124 WS125 WS226 WS219 WS221 WS223 WS224 WS225 WD101
    WD102 WD103 WD104 WD105 WD106 WD107 WD108 WD109 WD110 WD111 WD112 WD113
    WD114 WD115 WD116 WD117 WD118 WD119 WD120 WD121 WD122 WD123 WD124 WD125
    WD126 WD127 WD128 WD129 WN101 WN102 WN103 WN104 WN105 WN106 WN107 WN108
    WN109 WN110 WN111 WN112 WN113 WN114 WN115 WN116 WN117 WN118 WN119 WN120
    WN121 WN122 WN123 WN124 WN125 WN126 WN127 WN128 WN129 WA124 WA127 WA128
    WA129 WA130 WA131 WA132 WA133 WA137 WA138 WA134 WA135 WA136 WD130 WD131
    WD132 WD136 WD137 WD133 WD134 WD135 WH125 WH128 WH129 WH130 WH131 WH132
    WH133 WH134 WH138 WH139 WH135 WH136 WH137 WM125 WM128 WM129 WM130 WM132
    WM133 WM134 WM138 WM139 WM135 WM136 WM137 WN130 WN131 WN132 WN136 WN137
    WN133 WN134 WN135 WP125 WP127 WP128 WP129 WP130 WP131 WP132 WP133 WP137
    WP138 WP134 WP135 WP136 WS126 WS128 WS129 WS130 WS131 WS132 WS133 WS134
    WS138 WS139 WS135 WS136 WS137 WS227 WS228 WS230 WS231 WS232 WS233 WS234
    WS235 WS236 WS240 WS241 WS237 WS238 WS239
    """.split()
)

# GmSetEffects[] in OnSever.cpp, in order 1..14.
GM_SET_EFFECTS: tuple[tuple[str, str], ...] = (
    (
        "Verus weapon + armor [Force of Ancients]",
        "WA130 WC129 WD129 WH131 WM131 WN129 WP130 WS131 WS233 WT130 WV129 DA302 DA402",
    ),
    (
        "Verus gauntlets + boots + armlet [Wisdom of Ancients]",
        "DG128 DB128 OA228",
    ),
    (
        "Abyss weapon + armor [Force of Ancients]",
        "WA131 WC130 WD130 WH132 WM132 WN130 WP131 WS132 WS234 WT131 WV130 DA303 DA403",
    ),
    (
        "Abyss gauntlets + boots + armlet [Wisdom of Ancients]",
        "DG129 DB129 OA229",
    ),
    (
        "Vertex weapon + armor [Baptism of Fire]",
        "WA132 WC131 WD131 WH133 WM133 WN131 WP132 WS133 WS235 WT132 WV131 DA304 DA404",
    ),
    (
        "Vertex gauntlets + boots + armlet [Grit of Fire]",
        "DG131 DB144 OA230",
    ),
    (
        "Lunatic weapon + armor [Baptism of Fire]",
        "WA133 WC132 WD132 WH134 WM134 WN132 WP133 WS134 WS236 WT133 WV132 DA305 DA405",
    ),
    (
        "Lunatic gauntlets + boots + armlet [Grit of Fire]",
        "DG132 DB145 OA238",
    ),
    (
        "Amentia weapon + armor [Power of Crystal]",
        "WA134 WC133 WD133 WH135 WM135 WN133 WP134 WS135 WS237 WT134 WV133 DA306 DA406",
    ),
    (
        "Amentia gauntlets + boots + armlet [Curse of the Crystal]",
        "DG133 DB146 OA239",
    ),
    (
        "Titoum weapon + armor [Dream of the Past]",
        "WA136 WC135 WD135 WH137 WM137 WN135 WP136 WS137 WS239 WT136 WV135 DA308 DA408",
    ),
    (
        "Titoum gauntlets + boots + armlet [Hope of the Future]",
        "DG135 DB148 OA241",
    ),
    (
        "Verus amulet + 2 rings [Verus Jewels]",
        "OA129 OR129 OR129",
    ),
    (
        "Boss items [Evidence of a Strong Person]",
        "DG150 OA251 OA252 OR249",
    ),
)

PREMIUM_ITEM_NAMES = {
    1: "Third Eyes",
    2: "EXP Potion",
    3: "Vampiric Cuspid",
    4: "Mana Recharge Potion",
    5: "Might of Awell",
    6: "Mana Reduce Potion",
    7: "Phoenix Pet",
    8: "Help Pet Terri",
    9: "Help Pet Nepsis",
    10: "Help Pet Io",
    11: "Help Pet Mute",
    12: "Vampiric Cuspid EX",
    13: "Stamina Reduce Potion",
}


@dataclass(frozen=True)
class GeneratedItem:
    requirement: ItemRequirement
    info: ItemInfo

    @property
    def data(self) -> bytes:
        return self.info.to_bytes()


@dataclass(frozen=True)
class DeckSelection:
    mask: int
    items: tuple[GeneratedItem, ...]


def deck_item_ordinal(requirement: ItemRequirement) -> int:
    name = requirement.code_name
    if len(name) != 5 or not name[3:].isdigit():
        return 0
    return int(name[3:])


def deck_is_new_gear(requirement: ItemRequirement) -> bool:
    return requirement.code_name.upper() in DECK_NEW_GEAR_CODES


def weapon_is_two_handed(requirement: ItemRequirement) -> bool:
    return requirement.code_name.upper() in DECK_TWO_HANDED_CODES


def _create_item(
    requirement: ItemRequirement,
    *,
    head: int,
    rng: random.Random | None,
    max_mode: bool | None,
    job_code: int = 0,
    created_at: int | None = None,
) -> ItemInfo:
    return item_info_from_requirement(
        requirement,
        head=head,
        rng=rng,
        max_mode=max_mode,
        job_code=job_code,
        created_at=created_at,
    )


def pick_deck_item(
    catalog: ItemRequirementCatalog,
    family: int,
    max_level: int,
    job_code: int,
    *,
    aging: int = 0,
    new_head: Callable[[], int],
    rng: random.Random | None = None,
    requirements: tuple[ItemRequirement, ...] | None = None,
    max_mode: bool = True,
    created_at: int | None = None,
) -> GeneratedItem | None:
    all_requirements = (
        requirements if requirements is not None else catalog.all_requirements()
    )
    candidates: list[ItemRequirement] = []
    for requirement in all_requirements:
        if (requirement.code & 0xFFFF0000) != family:
            continue
        if requirement.unique or requirement.level > max_level:
            continue
        if not can_class_use_weapon(job_code, requirement.code):
            continue
        ordinal = deck_item_ordinal(requirement)
        if ordinal <= 0:
            continue
        if ordinal > 30 and not deck_is_new_gear(requirement):
            continue
        candidates.append(requirement)
    if not candidates:
        return None
    chosen = max(
        candidates,
        key=lambda requirement: (
            requirement.level,
            deck_item_ordinal(requirement),
        ),
    )
    head = new_head()
    info = _create_item(
        chosen,
        head=head,
        rng=rng,
        max_mode=max_mode,
        job_code=job_code,
        created_at=created_at,
    )
    if aging > 0:
        original_level = struct.unpack_from(
            "<i", info.data, ITEM_LEVEL_OFFSET
        )[0]
        aged = age_item_info(info.to_bytes(), aging)
        info = ItemInfo(aged)
        struct.pack_into("<i", info.data, ITEM_LEVEL_OFFSET, original_level)
        item_head = struct.unpack_from("<I", info.data, ITEM_HEAD_OFFSET)[0]
        info.seal(item_head)
    return GeneratedItem(chosen, info)


def select_deck(
    catalog: ItemRequirementCatalog,
    level: int,
    job_code: int,
    *,
    aging: int = 0,
    new_head: Callable[[], int],
    rng: random.Random | None = None,
    created_at: int | None = None,
) -> DeckSelection:
    """Replicate GmDeckOut for the given level/job/aging."""
    job = job_code & 0xFFFF
    caster = job in CASTER_JOBS
    requirements = catalog.all_requirements()
    items: list[GeneratedItem] = []
    mask = 0

    weapon_family = DECK_WEAPON_FAMILIES.get(job, 0)
    if weapon_family:
        weapon = pick_deck_item(
            catalog,
            weapon_family,
            level,
            job,
            aging=aging,
            new_head=new_head,
            rng=rng,
            requirements=requirements,
            created_at=created_at,
        )
        if weapon is not None:
            items.append(weapon)
            mask |= POS_RHAND
            if weapon_is_two_handed(weapon.requirement):
                mask |= POS_LHAND
            elif job not in NO_OFFHAND_JOBS:
                offhand = pick_deck_item(
                    catalog,
                    FAMILY_ORB if caster else FAMILY_SHIELD,
                    level,
                    job,
                    aging=aging,
                    new_head=new_head,
                    rng=rng,
                    requirements=requirements,
                    created_at=created_at,
                )
                if offhand is not None:
                    items.append(offhand)
                    mask |= POS_LHAND

    slots = (
        (FAMILY_ROBE if caster else FAMILY_ARMOR, POS_ARMOR),
        (FAMILY_BOOTS, POS_BOOTS),
        (FAMILY_GLOVES, POS_GLOVES),
        (FAMILY_ARMLET, POS_ARMLET),
        (FAMILY_AMULET, POS_AMULET),
        (FAMILY_SHELTOM, POS_SHELTOM),
        (FAMILY_RING, POS_LRING),
        (FAMILY_RING, POS_RRING),
    )
    for family, bit in slots:
        item = pick_deck_item(
            catalog,
            family,
            level,
            job,
            aging=aging,
            new_head=new_head,
            rng=rng,
            requirements=requirements,
            created_at=created_at,
        )
        if item is not None:
            items.append(item)
            mask |= bit
    return DeckSelection(mask, tuple(items))


def select_set_effect(
    catalog: ItemRequirementCatalog,
    number: int,
    job_code: int,
    *,
    new_head: Callable[[], int],
    rng: random.Random | None = None,
    created_at: int | None = None,
) -> tuple[GeneratedItem, ...]:
    """Replicate GmSetEffect N; returns the generated items in give order."""
    if not 1 <= number <= len(GM_SET_EFFECTS):
        raise ValueError("invalid set effect number")
    job = job_code & 0xFFFF
    caster = job in CASTER_JOBS
    class_weapon = DECK_WEAPON_FAMILIES.get(job)
    codes: list[int] = []
    any_weapon = 0
    weapon = 0
    _name, code_tokens = GM_SET_EFFECTS[number - 1]
    for token in code_tokens.split():
        code = item_code_from_name(token)
        if code is None:
            continue
        requirement = catalog.get(code)
        if requirement is None:
            continue
        if (code & 0xFF000000) == 0x01000000:
            if not any_weapon:
                any_weapon = code
            family = code & 0xFFFF0000
            if family == class_weapon and not weapon:
                weapon = code
            continue
        family = code & 0xFFFF0000
        if family == FAMILY_ARMOR and caster:
            continue
        if family == FAMILY_ROBE and not caster:
            continue
        if len(codes) < 15:
            codes.append(code)
    if not weapon:
        weapon = any_weapon
    if weapon and len(codes) < 16:
        codes.append(weapon)

    result: list[GeneratedItem] = []
    for code in codes:
        requirement = catalog.get(code)
        if requirement is None:
            continue
        info = _create_item(
            requirement,
            head=new_head(),
            rng=rng,
            max_mode=True,
            job_code=job,
            created_at=created_at,
        )
        result.append(GeneratedItem(requirement, info))
    return tuple(result)


__all__ = [
    "CASTER_JOBS",
    "DECK_NEW_GEAR_CODES",
    "DECK_TWO_HANDED_CODES",
    "DECK_WEAPON_FAMILIES",
    "DeckSelection",
    "GM_SET_EFFECTS",
    "GeneratedItem",
    "PREMIUM_ITEM_NAMES",
    "deck_is_new_gear",
    "deck_item_ordinal",
    "pick_deck_item",
    "select_deck",
    "select_set_effect",
    "weapon_is_two_handed",
]
