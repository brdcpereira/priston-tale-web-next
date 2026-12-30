from __future__ import annotations

import random
import struct

from .compression import encode_compress
from .item_requirements import JOB_BITS_BY_CODE, ItemRequirement

ITEM_INFO_SIZE = 532
ITEM_INFO_VERSION = 12
ITEM_NAME_MAX = 32
MONEY_ITEM_CODE = 0x05010100
ITEM_INFO_MONEY_OFFSET = 204  # sITEMINFO::Money (244 is JobCodeMask)

ITEM_HEAD_OFFSET = 4
ITEM_CHECKSUM_OFFSET = 16
ITEM_DURABILITY_OFFSET = 20
ITEM_CODE_OFFSET = 24
ITEM_NAME_OFFSET = 28
ITEM_WEIGHT_OFFSET = 60
ITEM_PRICE_OFFSET = 64
ITEM_POTION_COUNT_OFFSET = 72
ITEM_RESISTANCE_OFFSET = 76
ITEM_DURABILITY_CURRENT_OFFSET = 20
ITEM_DAMAGE_OFFSET = 100
ITEM_SHOOTING_RANGE_OFFSET = 104
ITEM_ATTACK_SPEED_OFFSET = 108
ITEM_ATTACK_RATING_OFFSET = 112
ITEM_CRITICAL_OFFSET = 116
ITEM_ABSORB_OFFSET = 120
ITEM_DEFENCE_OFFSET = 124
ITEM_BLOCK_OFFSET = 128
ITEM_SPEED_OFFSET = 132
ITEM_POTION_SPACE_OFFSET = 136
ITEM_MAGIC_MASTERY_OFFSET = 140
ITEM_MANA_REGEN_OFFSET = 144
ITEM_LIFE_REGEN_OFFSET = 148
ITEM_STAMINA_REGEN_OFFSET = 152
ITEM_INCREASE_LIFE_OFFSET = 156
ITEM_INCREASE_MANA_OFFSET = 160
ITEM_INCREASE_STAMINA_OFFSET = 164
ITEM_LEVEL_OFFSET = 168
ITEM_STRENGTH_OFFSET = 172
ITEM_SPIRIT_OFFSET = 176
ITEM_TALENT_OFFSET = 180
ITEM_DEXTERITY_OFFSET = 184
ITEM_HEALTH_OFFSET = 188
ITEM_MANA_RESTORE_OFFSET = 192
ITEM_LIFE_RESTORE_OFFSET = 196
ITEM_STAMINA_RESTORE_OFFSET = 200
ITEM_UNIQUE_OFFSET = 224
ITEM_JOB_CODE_MASK_OFFSET = 244
ITEM_JOB_ITEM_OFFSET = 248
ITEM_JOB_ADD_ABSORB_OFFSET = 248
ITEM_JOB_ADD_DEFENCE_OFFSET = 252
ITEM_JOB_ADD_SPEED_OFFSET = 256
ITEM_JOB_ADD_BLOCK_OFFSET = 260
ITEM_JOB_ADD_ATTACK_SPEED_OFFSET = 264
ITEM_JOB_ADD_CRITICAL_OFFSET = 268
ITEM_JOB_ADD_SHOOTING_RANGE_OFFSET = 272
ITEM_JOB_ADD_MAGIC_MASTERY_OFFSET = 276
ITEM_JOB_LEVEL_MANA_OFFSET = 312
ITEM_JOB_LEVEL_LIFE_OFFSET = 316
ITEM_JOB_LEVEL_ATTACK_RATING_OFFSET = 320
ITEM_JOB_LEVEL_DAMAGE_OFFSET = 324
ITEM_JOB_PER_MANA_REGEN_OFFSET = 328
ITEM_JOB_PER_LIFE_REGEN_OFFSET = 332
ITEM_JOB_PER_STAMINA_REGEN_OFFSET = 336
ITEM_JOB_ITEM_END_OFFSET = 468
ITEM_KIND_CODE_OFFSET = 468
ITEM_AGING_NUM_OFFSET = 476
ITEM_CREATE_TIME_OFFSET = 492

ITEM_KIND_AGING = 2

# sSpecialRevision[] in fileread.cpp: (level, strength, spirit, talent,
# dexterity, health) percentage ranges by job bit.
SPECIAL_JOB_REVISIONS = {
    0x00000001: (
        (0, 0), (5, 15), (-20, -10), (0, 0), (-25, -15), (0, 0)
    ),
    0x00000002: (
        (0, 0), (10, 15), (-20, -15), (0, 0), (-20, -15), (0, 0)
    ),
    0x00000004: (
        (0, 0), (10, 15), (-20, -15), (0, 0), (-25, -15), (0, 0)
    ),
    0x00000008: (
        (0, 0), (-25, -15), (-20, -10), (0, 0), (15, 25), (0, 0)
    ),
    0x00010000: (
        (0, 0), (5, 15), (-15, -10), (5, 10), (-25, -15), (0, 0)
    ),
    0x00020000: (
        (0, 0), (-20, -15), (-20, -10), (0, 0), (15, 25), (0, 0)
    ),
    0x00040000: (
        (0, 0), (-25, -20), (15, 20), (-15, -10), (-20, -15), (0, 0)
    ),
    0x00080000: (
        (0, 0), (-25, -20), (15, 25), (-15, -10), (-20, -15), (0, 0)
    ),
}

SPECIAL_REVISION_OFFSETS = (
    168,  # Level
    172,  # Strength
    176,  # Spirit
    180,  # Talent
    184,  # Dexterity
    188,  # Health
)

CHECK_RANGES = (
    (24, 4),
    (28, 32),
    (60, 4),
    (64, 4),
    (76, 16),
    (100, 4),
    (120, 4),
    (124, 4),
    (128, 4),
    (104, 4),
    (108, 4),
    (112, 4),
    (116, 4),
    (132, 4),
    (136, 4),
    (140, 4),
    (144, 4),
    (148, 4),
    (152, 4),
    (156, 4),
    (160, 4),
    (164, 4),
    (168, 4),
    (172, 4),
    (176, 4),
    (180, 4),
    (184, 4),
    (188, 4),
    (192, 4),
    (196, 4),
    (200, 4),
    (204, 4),
    (244, 4),
    (248, 220),
)


def _signed_byte(value: int) -> int:
    value &= 0xFF
    return value if value < 0x80 else value - 0x100


# rsGetRefromItemCode2 (ItemForm2.h): every sITEMINFO field, in its own order.
_FORM_RANGES = (
    (140, 4), (144, 4), (148, 4), (152, 4), (156, 4), (160, 4), (164, 4),
    (192, 4), (196, 4), (200, 4), (204, 4), (244, 4), (248, 220), (224, 4),
    (228, 4), (232, 8), (220, 4), (240, 4), (60, 4), (64, 4), (120, 4),
    (124, 4), (128, 4), (104, 4), (108, 4), (112, 4), (116, 4), (132, 4),
    (136, 4), (76, 16), (100, 4), (188, 4), (168, 4), (172, 4), (176, 4),
    (180, 4), (184, 4), (24, 4), (28, 32),
)


def item_form_key(data: bytes | bytearray) -> int:
    """ItemHeader.dwTime as the client's CheckItemForm expects it.

    Anything but gold and potions is rejected (and the client disconnects)
    when this is wrong. Reads dwHead and dwChkSum from ``data``.
    """
    head = struct.unpack_from("<I", data, 4)[0]
    checksum = struct.unpack_from("<I", data, 16)[0]
    protect = struct.unpack_from("<2h", data, 484)
    created = struct.unpack_from("<I", data, 492)[0]
    code = (checksum * struct.unpack_from("<I", data, 24)[0]) & 0xF5F5
    counter = checksum
    for offset, length in _FORM_RANGES:
        for index, value in enumerate(data[offset : offset + length]):
            signed = _signed_byte(value)
            code = (code + (signed + 1) * ((counter & 0xFCF) + 5)) & 0xFFFFFFFF
            counter = (counter + (index + signed + 1) * 43) & 0xFFFFFFFF
    code ^= ((protect[0] * 7) ^ (protect[1] * 9)) & 0xFFFFFFFF
    code = (code + ((created & 0xFFFF) << 2)) & 0xFFFFFFFF
    return (code ^ head ^ ((checksum + code) << 14)) & 0xFFFFFFFF


def item_checksum(data: bytes | bytearray, head: int) -> int:
    code = 0
    counter = head & 0xFFFFFFFF
    for offset, length in CHECK_RANGES:
        for value in data[offset : offset + length]:
            code = (
                code
                + (_signed_byte(value) & 0xFFFFFFFF)
                * ((counter & 0x1FFF) + 1)
            ) & 0xFFFFFFFF
            counter += 1
    return code


class ItemInfo:
    size = ITEM_INFO_SIZE

    def __init__(self, data: bytes | bytearray | None = None) -> None:
        if data is None:
            self.data = bytearray(ITEM_INFO_SIZE)
            struct.pack_into("<I", self.data, 0, ITEM_INFO_SIZE)
        else:
            if len(data) != ITEM_INFO_SIZE:
                raise ValueError("invalid sITEMINFO size")
            self.data = bytearray(data)

    def set(self, offset: int, fmt: str, *values) -> None:
        struct.pack_into(fmt, self.data, offset, *values)

    def set_code(self, code: int) -> None:
        self.set(24, "<I", code & 0xFFFFFFFF)

    def set_name(self, name: str) -> None:
        raw = name.encode("utf-8")[: ITEM_NAME_MAX - 1]
        self.data[28 : 28 + ITEM_NAME_MAX] = b"\x00" * ITEM_NAME_MAX
        self.data[28 : 28 + len(raw)] = raw

    def seal(self, head: int) -> int:
        head &= 0xFFFFFFFF
        checksum = item_checksum(self.data, head)
        self.set(4, "<I", head)
        self.set(8, "<I", ITEM_INFO_VERSION)
        self.set(12, "<I", 0)
        self.set(16, "<I", checksum)
        self.set(96, "<I", (checksum + struct.unpack_from("<I", self.data, 24)[0]) & 0xFFFFFFFF)
        self.set(212, "<I", head)
        self.set(216, "<I", checksum)
        self.set(12, "<I", item_form_key(self.data))
        return checksum

    def to_bytes(self) -> bytes:
        return bytes(self.data)

    def compressed(self) -> bytes:
        return encode_compress(self.to_bytes())


def _pick_int(
    low: int, high: int, rng: random.Random | None, max_mode: bool | None
) -> int:
    if high == 0:
        return low
    if low == high:
        return low
    if max_mode is True:
        return max(low, high)
    if max_mode is False:
        return min(low, high)
    if rng is not None:
        return rng.randint(min(low, high), max(low, high))
    return (low + high) // 2


def _pick_float(
    low: float,
    high: float,
    rng: random.Random | None,
    max_mode: bool | None,
    *,
    digits: int = 1,
) -> float:
    if high == 0.0:
        return low
    if low == high:
        return low
    if max_mode is True:
        return max(low, high)
    if max_mode is False:
        return min(low, high)
    if rng is not None:
        return round(rng.uniform(min(low, high), max(low, high)), digits)
    return round((low + high) / 2.0, digits)


def _pick_revision_stat(
    pair: tuple[int, int],
    rng: random.Random | None,
    max_mode: bool | None,
) -> int:
    low, high = pair
    if max_mode is True:
        return min(low, high)
    if max_mode is False:
        return max(low, high)
    if rng is not None:
        return rng.randint(min(low, high), max(low, high))
    return min(low, high)


def _apply_specialisation(
    info: ItemInfo,
    requirement: ItemRequirement,
    rng: random.Random | None,
    max_mode: bool | None,
    job_code: int,
) -> None:
    data = info.data
    fixed_mask = requirement.job_mask & 0xFFFFFFFF
    random_masks = requirement.random_job_masks
    struct.pack_into("<I", data, ITEM_JOB_CODE_MASK_OFFSET, fixed_mask)
    if not (fixed_mask or random_masks):
        return

    sp_job = job_code & 0xFFFF
    temp_job_code = 0
    if sp_job >= 100:
        temp_job_code = sp_job - 100
        sp_job = 0
    forced_bit = JOB_BITS_BY_CODE.get(sp_job, 0) if sp_job else 0
    if sp_job > 0:
        if forced_bit not in random_masks and forced_bit != fixed_mask:
            sp_job = 0
            forced_bit = 0

    if max_mode is True and not sp_job:
        outer = 100
    elif rng is not None:
        outer = rng.randrange(10)
    else:
        outer = 0 if sp_job else 100

    if not (outer <= 3 or sp_job):
        return

    mask = fixed_mask
    if rng is not None:
        inner = rng.randrange(10)
    else:
        inner = 9
    if inner < 3 and random_masks:
        mask = 0
    if not mask and random_masks:
        if temp_job_code > 0:
            temp_bit = JOB_BITS_BY_CODE.get(temp_job_code, 0)
            candidates = [bit for bit in random_masks if bit != temp_bit]
            if candidates:
                mask = (
                    candidates[rng.randrange(len(candidates))]
                    if rng is not None
                    else candidates[0]
                )
        elif rng is not None:
            mask = random_masks[rng.randrange(len(random_masks))]
        else:
            mask = random_masks[0]
    if sp_job > 0 and forced_bit:
        mask = forced_bit
    if not mask:
        struct.pack_into("<I", data, ITEM_JOB_CODE_MASK_OFFSET, 0)
        data[ITEM_JOB_ITEM_OFFSET:ITEM_JOB_ITEM_END_OFFSET] = (
            b"\x00" * (ITEM_JOB_ITEM_END_OFFSET - ITEM_JOB_ITEM_OFFSET)
        )
        return

    struct.pack_into("<I", data, ITEM_JOB_CODE_MASK_OFFSET, mask)
    price = struct.unpack_from("<i", data, ITEM_PRICE_OFFSET)[0]
    struct.pack_into(
        "<i", data, ITEM_PRICE_OFFSET, price + (price * 2) // 10
    )

    revision = SPECIAL_JOB_REVISIONS.get(mask)
    if revision is not None:
        for offset, pair in zip(SPECIAL_REVISION_OFFSETS, revision):
            if not pair[0]:
                continue
            base = struct.unpack_from("<i", data, offset)[0]
            if not base:
                continue
            value = _pick_revision_stat(pair, rng, max_mode)
            struct.pack_into(
                "<i", data, offset, base + int(base * value / 100)
            )

    if requirement.special_absorb[1] != 0.0:
        add_absorb = _pick_float(
            requirement.special_absorb[0],
            requirement.special_absorb[1],
            rng,
            max_mode,
            digits=2,
        )
    else:
        add_absorb = requirement.special_absorb[0]
    struct.pack_into("<f", data, ITEM_JOB_ADD_ABSORB_OFFSET, add_absorb)
    add_defence = (
        _pick_int(
            requirement.special_defence[0],
            requirement.special_defence[1],
            rng,
            max_mode,
        )
        if requirement.special_defence[1]
        else requirement.special_defence[0]
    )
    struct.pack_into("<i", data, ITEM_JOB_ADD_DEFENCE_OFFSET, add_defence)
    add_speed = (
        _pick_float(
            requirement.special_speed[0],
            requirement.special_speed[1],
            rng,
            max_mode,
            digits=2,
        )
        if requirement.special_speed[1] != 0.0
        else requirement.special_speed[0]
    )
    struct.pack_into("<f", data, ITEM_JOB_ADD_SPEED_OFFSET, add_speed)
    struct.pack_into(
        "<f",
        data,
        ITEM_JOB_ADD_BLOCK_OFFSET,
        requirement.special_block_rating,
    )
    struct.pack_into(
        "<i",
        data,
        ITEM_JOB_ADD_ATTACK_SPEED_OFFSET,
        requirement.special_attack_speed,
    )
    struct.pack_into(
        "<i",
        data,
        ITEM_JOB_ADD_CRITICAL_OFFSET,
        requirement.special_critical_hit,
    )
    struct.pack_into(
        "<i",
        data,
        ITEM_JOB_ADD_SHOOTING_RANGE_OFFSET,
        requirement.special_shooting_range,
    )
    add_mastery = (
        _pick_float(
            requirement.special_magic_mastery[0],
            requirement.special_magic_mastery[1],
            rng,
            max_mode,
            digits=2,
        )
        if requirement.special_magic_mastery[1] != 0.0
        else requirement.special_magic_mastery[0]
    )
    struct.pack_into(
        "<f", data, ITEM_JOB_ADD_MAGIC_MASTERY_OFFSET, add_mastery
    )
    struct.pack_into(
        "<i",
        data,
        ITEM_JOB_LEVEL_MANA_OFFSET,
        requirement.special_level_mana,
    )
    struct.pack_into(
        "<i",
        data,
        ITEM_JOB_LEVEL_LIFE_OFFSET,
        requirement.special_level_life,
    )
    level_attack_rating = (
        _pick_int(
            requirement.special_attack_rating[0],
            requirement.special_attack_rating[1],
            rng,
            max_mode,
        )
        if requirement.special_attack_rating[1]
        else requirement.special_attack_rating[0]
    )
    struct.pack_into(
        "<i",
        data,
        ITEM_JOB_LEVEL_ATTACK_RATING_OFFSET,
        level_attack_rating,
    )
    struct.pack_into(
        "<2h",
        data,
        ITEM_JOB_LEVEL_DAMAGE_OFFSET,
        requirement.special_damage[0],
        requirement.special_damage[1],
    )
    per_mana_regen = (
        _pick_float(
            requirement.special_mana_regen[0],
            requirement.special_mana_regen[1],
            rng,
            max_mode,
            digits=2,
        )
        if requirement.special_mana_regen[1] != 0.0
        else requirement.special_mana_regen[0]
    )
    struct.pack_into(
        "<f", data, ITEM_JOB_PER_MANA_REGEN_OFFSET, per_mana_regen
    )
    struct.pack_into(
        "<f",
        data,
        ITEM_JOB_PER_LIFE_REGEN_OFFSET,
        requirement.special_life_regen,
    )
    struct.pack_into(
        "<f",
        data,
        ITEM_JOB_PER_STAMINA_REGEN_OFFSET,
        requirement.special_stamina_regen,
    )


def item_info_from_requirement(
    requirement: ItemRequirement,
    head: int = 1,
    *,
    rng: random.Random | None = None,
    max_mode: bool | None = None,
    job_code: int = 0,
    created_at: int | None = None,
) -> ItemInfo:
    """Build an sITEMINFO from the OpenItem definition.

    ``rng`` rolls the same ranges as CreateDefItem; without it the midpoint is
    used so shop listings stay deterministic. ``max_mode`` picks the best
    (True) or worst (False) value of every range, as the GM cheats do.
    ``job_code`` requests class specialisation (SpJobCode in CreateDefItem).
    """
    info = ItemInfo()
    info.set_code(requirement.code)
    info.set_name(requirement.name or requirement.code_name)
    info.set(ITEM_WEIGHT_OFFSET, "<i", requirement.weight)
    info.set(ITEM_PRICE_OFFSET, "<i", requirement.price)
    info.set(ITEM_POTION_COUNT_OFFSET, "<i", 1)
    info.set(
        ITEM_UNIQUE_OFFSET,
        "<I",
        1 if requirement.unique else 0,
    )

    durability_min, durability_max = requirement.durability
    if durability_min:
        maximum = (
            _pick_int(durability_min, durability_max, rng, max_mode)
            if durability_max
            else durability_min
        )
        current = _pick_int(maximum // 2, maximum, rng, max_mode)
        info.set(
            ITEM_DURABILITY_CURRENT_OFFSET,
            "<2h",
            current,
            maximum,
        )

    resistances = list(requirement.resistances) + [0] * 16
    rolled_resistance = []
    for index in range(8):
        low = int(resistances[index * 2])
        high = int(resistances[index * 2 + 1])
        rolled_resistance.append(
            _pick_int(low, high, rng, max_mode) if high else low
        )
    info.set(ITEM_RESISTANCE_OFFSET, "<8h", *rolled_resistance)

    damage = requirement.damage
    if damage[1] or damage[3]:
        info.set(
            ITEM_DAMAGE_OFFSET,
            "<2h",
            _pick_int(damage[0], damage[1], rng, max_mode),
            _pick_int(damage[2], damage[3], rng, max_mode),
        )
    info.set(ITEM_SHOOTING_RANGE_OFFSET, "<i", requirement.shooting_range)
    info.set(ITEM_ATTACK_SPEED_OFFSET, "<i", requirement.attack_speed)
    info.set(
        ITEM_ATTACK_RATING_OFFSET,
        "<i",
        _pick_int(
            requirement.attack_rating[0],
            requirement.attack_rating[1],
            rng,
            max_mode,
        ),
    )
    info.set(ITEM_CRITICAL_OFFSET, "<i", requirement.critical_hit)
    info.set(
        ITEM_ABSORB_OFFSET,
        "<f",
        _pick_float(
            requirement.absorb[0],
            requirement.absorb[1],
            rng,
            max_mode,
            digits=1,
        ),
    )
    info.set(
        ITEM_DEFENCE_OFFSET,
        "<i",
        _pick_int(
            requirement.defence[0],
            requirement.defence[1],
            rng,
            max_mode,
        ),
    )
    info.set(
        ITEM_BLOCK_OFFSET,
        "<f",
        _pick_float(
            requirement.block_rating[0],
            requirement.block_rating[1],
            rng,
            max_mode,
            digits=2,
        ),
    )
    info.set(
        ITEM_SPEED_OFFSET,
        "<f",
        _pick_float(
            requirement.speed[0],
            requirement.speed[1],
            rng,
            max_mode,
            digits=1,
        ),
    )
    info.set(ITEM_POTION_SPACE_OFFSET, "<i", requirement.potion_space)
    info.set(ITEM_MAGIC_MASTERY_OFFSET, "<f", requirement.magic_mastery)
    info.set(
        ITEM_MANA_REGEN_OFFSET,
        "<f",
        _pick_float(
            requirement.mana_regen[0],
            requirement.mana_regen[1],
            rng,
            max_mode,
            digits=1,
        ),
    )
    info.set(
        ITEM_LIFE_REGEN_OFFSET,
        "<f",
        _pick_float(
            requirement.life_regen[0],
            requirement.life_regen[1],
            rng,
            max_mode,
            digits=1,
        ),
    )
    info.set(
        ITEM_STAMINA_REGEN_OFFSET,
        "<f",
        _pick_float(
            requirement.stamina_regen[0],
            requirement.stamina_regen[1],
            rng,
            max_mode,
            digits=1,
        ),
    )
    info.set(
        ITEM_INCREASE_LIFE_OFFSET,
        "<f",
        float(
            _pick_int(
                requirement.increase_life[0],
                requirement.increase_life[1],
                rng,
                max_mode,
            )
        ),
    )
    info.set(
        ITEM_INCREASE_MANA_OFFSET,
        "<f",
        float(
            _pick_int(
                requirement.increase_mana[0],
                requirement.increase_mana[1],
                rng,
                max_mode,
            )
        ),
    )
    info.set(
        ITEM_INCREASE_STAMINA_OFFSET,
        "<f",
        float(
            _pick_int(
                requirement.increase_stamina[0],
                requirement.increase_stamina[1],
                rng,
                max_mode,
            )
        ),
    )
    info.set(ITEM_LEVEL_OFFSET, "<i", requirement.level)
    info.set(ITEM_STRENGTH_OFFSET, "<i", requirement.strength)
    info.set(ITEM_SPIRIT_OFFSET, "<i", requirement.spirit)
    info.set(ITEM_TALENT_OFFSET, "<i", requirement.talent)
    info.set(ITEM_DEXTERITY_OFFSET, "<i", requirement.dexterity)
    info.set(ITEM_HEALTH_OFFSET, "<i", requirement.health)
    info.set(
        ITEM_MANA_RESTORE_OFFSET,
        "<2h",
        requirement.mana_restore,
        requirement.mana_restore,
    )
    info.set(
        ITEM_LIFE_RESTORE_OFFSET,
        "<2h",
        requirement.life_restore,
        requirement.life_restore,
    )
    info.set(
        ITEM_STAMINA_RESTORE_OFFSET,
        "<2h",
        requirement.stamina_restore,
        requirement.stamina_restore,
    )
    _apply_specialisation(info, requirement, rng, max_mode, job_code)
    if created_at is not None:
        info.set(
            ITEM_CREATE_TIME_OFFSET,
            "<I",
            int(created_at) & 0xFFFFFFFF,
        )
    info.seal(head)
    return info


def _aging_damage(data: bytearray, aging_num: int) -> None:
    first, second = struct.unpack_from("<2h", data, ITEM_DAMAGE_OFFSET)
    first += 1
    second += 1
    if aging_num >= 9:
        first += 1
        second += 1
    if aging_num >= 19:
        first += 1
        second += 1
    struct.pack_into("<2h", data, ITEM_DAMAGE_OFFSET, first, second)


def _aging_attack_rate(data: bytearray, amount: int) -> None:
    rating = struct.unpack_from("<i", data, ITEM_ATTACK_RATING_OFFSET)[0]
    struct.pack_into("<i", data, ITEM_ATTACK_RATING_OFFSET, rating + amount)


def _aging_durability(data: bytearray) -> None:
    current, maximum = struct.unpack_from(
        "<2h", data, ITEM_DURABILITY_CURRENT_OFFSET
    )
    loss = int(maximum / 100) + 1
    maximum -= loss
    if maximum < 0:
        maximum = 0
    if current > maximum:
        current = maximum
    struct.pack_into(
        "<2h", data, ITEM_DURABILITY_CURRENT_OFFSET, current, maximum
    )


def _aging_critical(data: bytearray, aging_num: int) -> None:
    if aging_num and aging_num % 2 == 1:
        critical = struct.unpack_from("<i", data, ITEM_CRITICAL_OFFSET)[0]
        struct.pack_into("<i", data, ITEM_CRITICAL_OFFSET, critical + 1)


def _aging_block(data: bytearray, aging_num: int) -> None:
    if aging_num and aging_num % 2 == 1:
        block = struct.unpack_from("<f", data, ITEM_BLOCK_OFFSET)[0]
        struct.pack_into("<f", data, ITEM_BLOCK_OFFSET, block + 1.0)


def _aging_defence(data: bytearray, percent: int) -> None:
    defence = struct.unpack_from("<i", data, ITEM_DEFENCE_OFFSET)[0]
    gain = int(defence / (100.0 / percent))
    struct.pack_into("<i", data, ITEM_DEFENCE_OFFSET, defence + gain)


def _aging_absorb(data: bytearray, aging_num: int, percent: float) -> None:
    absorb = struct.unpack_from("<f", data, ITEM_ABSORB_OFFSET)[0]
    absorb += percent
    if aging_num >= 9:
        absorb += percent
    if aging_num >= 19:
        absorb += percent
    struct.pack_into("<f", data, ITEM_ABSORB_OFFSET, absorb)


def _age_item_once(data: bytearray, family: int, aging_num: int) -> None:
    if family == 0x01010000:  # WA1 axe
        _aging_damage(data, aging_num)
        _aging_attack_rate(data, 10)
        _aging_durability(data)
    elif family in (0x010B0000, 0x01020000):  # WV1 vambrace / WC1 claw
        _aging_damage(data, aging_num)
        _aging_attack_rate(data, 5)
        _aging_critical(data, aging_num)
    elif family == 0x01030000:  # WH1 hammer
        _aging_damage(data, aging_num)
        _aging_attack_rate(data, 10)
        _aging_durability(data)
    elif family in (0x01090000, 0x01040000):  # WN1 phantom / WM1 staff
        _aging_damage(data, aging_num)
        _aging_attack_rate(data, 10)
        mana = struct.unpack_from("<f", data, ITEM_INCREASE_MANA_OFFSET)[0]
        struct.pack_into("<f", data, ITEM_INCREASE_MANA_OFFSET, mana + 10.0)
    elif family == 0x01050000:  # WP1 spear
        _aging_damage(data, aging_num)
        _aging_attack_rate(data, 5)
        _aging_critical(data, aging_num)
    elif family == 0x01060000:  # WS1 bow
        _aging_damage(data, aging_num)
        _aging_critical(data, aging_num)
        _aging_durability(data)
    elif family in (0x010A0000, 0x01070000):  # WD1 dagger / WS2 sword
        _aging_damage(data, aging_num)
        _aging_attack_rate(data, 5)
        _aging_critical(data, aging_num)
    elif family == 0x01080000:  # WT1 throwing
        _aging_damage(data, aging_num)
        _aging_critical(data, aging_num)
    elif family == 0x02040000:  # DS1 shield
        _aging_block(data, aging_num)
        _aging_absorb(data, aging_num, 0.2)
        _aging_durability(data)
    elif family == 0x03030000:  # OM1 orb
        _aging_defence(data, 10)
        _aging_absorb(data, aging_num, 0.5)
        _aging_durability(data)
    elif family in (0x02010000, 0x02050000):  # DA1 / DA2 armor
        _aging_defence(data, 5)
        _aging_absorb(data, aging_num, 0.5)
        _aging_durability(data)
    elif family in (0x02020000, 0x02030000):  # DB1 boots / DG1 gloves
        _aging_defence(data, 10)
        _aging_absorb(data, aging_num, 0.5)
        _aging_durability(data)
    elif family == 0x03020000:  # OA2 armlet
        _aging_defence(data, 10)
        _aging_attack_rate(data, 5)
        _aging_durability(data)

    aging_num += 1
    struct.pack_into("<h", data, ITEM_AGING_NUM_OFFSET, aging_num)
    struct.pack_into("<h", data, ITEM_AGING_NUM_OFFSET + 2, 0)
    struct.pack_into("<2h", data, ITEM_AGING_NUM_OFFSET + 4, 0, 0)
    level = struct.unpack_from("<i", data, ITEM_LEVEL_OFFSET)[0]
    if level not in (100, 102, 105) and aging_num % 2 == 0:
        struct.pack_into("<i", data, ITEM_LEVEL_OFFSET, level + 1)


def apply_item_aging(info: ItemInfo, aging: int) -> None:
    if aging < 0:
        raise ValueError("aging must not be negative")
    data = info.data
    struct.pack_into("<I", data, ITEM_KIND_CODE_OFFSET, ITEM_KIND_AGING)
    if aging == 0:
        return
    code = struct.unpack_from("<I", data, ITEM_CODE_OFFSET)[0]
    family = code & 0xFFFF0000
    eligible = (
        0x01010000 <= family <= 0x02050000
        or family in (0x03020000, 0x03030000)
    )
    if not eligible:
        return
    for _ in range(aging):
        aging_num = struct.unpack_from("<h", data, ITEM_AGING_NUM_OFFSET)[0]
        _age_item_once(data, family, aging_num)


def age_item_info(data: bytes, aging: int) -> bytes:
    """Apply Legacy SetAgingItem to raw sITEMINFO bytes and reseal."""
    if aging < 0:
        raise ValueError("aging must not be negative")
    if len(data) != ITEM_INFO_SIZE:
        raise ValueError("invalid sITEMINFO size")
    info = ItemInfo(data)
    head = struct.unpack_from("<I", info.data, ITEM_HEAD_OFFSET)[0]
    apply_item_aging(info, aging)
    info.seal(head)
    return info.to_bytes()


def sell_price(
    price: int,
    durability: int,
    durability_max: int,
    price_div: int = 4,
) -> int:
    current = durability if durability else 1
    maximum = durability_max if durability_max else 1
    ratio = current / maximum
    value = int((price * ratio) + (price - (price * ratio)) * 0.25)
    value //= price_div
    return min(price // price_div, max(0, value))


__all__ = [
    "CHECK_RANGES",
    "ITEM_ABSORB_OFFSET",
    "ITEM_AGING_NUM_OFFSET",
    "ITEM_ATTACK_RATING_OFFSET",
    "ITEM_ATTACK_SPEED_OFFSET",
    "ITEM_BLOCK_OFFSET",
    "ITEM_CODE_OFFSET",
    "ITEM_CREATE_TIME_OFFSET",
    "ITEM_CRITICAL_OFFSET",
    "ITEM_DAMAGE_OFFSET",
    "ITEM_DEFENCE_OFFSET",
    "ITEM_DEXTERITY_OFFSET",
    "ITEM_DURABILITY_CURRENT_OFFSET",
    "ITEM_DURABILITY_OFFSET",
    "ITEM_HEAD_OFFSET",
    "ITEM_HEALTH_OFFSET",
    "ITEM_INCREASE_LIFE_OFFSET",
    "ITEM_INCREASE_MANA_OFFSET",
    "ITEM_INCREASE_STAMINA_OFFSET",
    "ITEM_INFO_MONEY_OFFSET",
    "ITEM_INFO_SIZE",
    "ITEM_INFO_VERSION",
    "ITEM_JOB_ADD_ABSORB_OFFSET",
    "ITEM_JOB_ADD_ATTACK_SPEED_OFFSET",
    "ITEM_JOB_ADD_BLOCK_OFFSET",
    "ITEM_JOB_ADD_CRITICAL_OFFSET",
    "ITEM_JOB_ADD_DEFENCE_OFFSET",
    "ITEM_JOB_ADD_MAGIC_MASTERY_OFFSET",
    "ITEM_JOB_ADD_SHOOTING_RANGE_OFFSET",
    "ITEM_JOB_ADD_SPEED_OFFSET",
    "ITEM_JOB_CODE_MASK_OFFSET",
    "ITEM_JOB_ITEM_END_OFFSET",
    "ITEM_JOB_ITEM_OFFSET",
    "ITEM_JOB_LEVEL_ATTACK_RATING_OFFSET",
    "ITEM_JOB_LEVEL_DAMAGE_OFFSET",
    "ITEM_JOB_LEVEL_LIFE_OFFSET",
    "ITEM_JOB_LEVEL_MANA_OFFSET",
    "ITEM_JOB_PER_LIFE_REGEN_OFFSET",
    "ITEM_JOB_PER_MANA_REGEN_OFFSET",
    "ITEM_JOB_PER_STAMINA_REGEN_OFFSET",
    "ITEM_KIND_AGING",
    "ITEM_KIND_CODE_OFFSET",
    "ITEM_LEVEL_OFFSET",
    "ITEM_LIFE_REGEN_OFFSET",
    "ITEM_LIFE_RESTORE_OFFSET",
    "ITEM_MAGIC_MASTERY_OFFSET",
    "ITEM_MANA_REGEN_OFFSET",
    "ITEM_MANA_RESTORE_OFFSET",
    "ITEM_NAME_MAX",
    "ITEM_NAME_OFFSET",
    "ITEM_POTION_COUNT_OFFSET",
    "ITEM_POTION_SPACE_OFFSET",
    "ITEM_PRICE_OFFSET",
    "ITEM_RESISTANCE_OFFSET",
    "ITEM_SHOOTING_RANGE_OFFSET",
    "ITEM_SPEED_OFFSET",
    "ITEM_STAMINA_REGEN_OFFSET",
    "ITEM_STAMINA_RESTORE_OFFSET",
    "ITEM_STRENGTH_OFFSET",
    "ITEM_SPIRIT_OFFSET",
    "ITEM_TALENT_OFFSET",
    "ITEM_UNIQUE_OFFSET",
    "ITEM_WEIGHT_OFFSET",
    "ItemInfo",
    "MONEY_ITEM_CODE",
    "SPECIAL_JOB_REVISIONS",
    "age_item_info",
    "apply_item_aging",
    "item_checksum",
    "item_info_from_requirement",
    "sell_price",
]
