"""Beginner helper blessing and Santa Hat blessing (legacy OnSever.cpp).

The helper NPCs (event code 121) grant one blessing per local day.  Days in a
row raise the tier: kind (60 min), grand (120 min), divine (180 min).  The
Santa Hat item gives the kind blessing of the player's level range for 24 h
and stacks with the helper blessing.  Record fields and ``smTRANS_COMMAND``
payloads follow the legacy layout.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

BEGINNER_BUFF_EVENT_CODE = 121
BEGINNER_BUFF_MAX_STREAK = 3
BEGINNER_BUFF_EXP = (50, 75, 100)
BEGINNER_BUFF_DROP = 30
BEGINNER_BUFF_MINUTES = (60, 120, 180)
BEGINNER_BUFF_HELPERS = ("", "Pria", "Stonia", "Tairee")
BEGINNER_BUFF_TIER_NAMES = ("", "kind", "grand", "divine")

XMAS_HAT_MINUTES = 24 * 60
XMAS_HAT_TIER = 1  # kind
XMAS_HAT_DROP_CHANCE = 20  # out of 10000 kills
COMBAT_PAUSE_SECONDS = 5 * 60  # 5 min without hitting a monster pauses
# OpenItem SP170 (Santa Hat).  The Python catalog resolves file names to this
# code; some legacy tables use sinSP1|sin70 (0x08015600), accepted as alias.
XMAS_HAT_ITEM_CODE = 0x08014600
XMAS_HAT_ITEM_CODES = (XMAS_HAT_ITEM_CODE, 0x08015600)
XMAS_HAT_USE_POTION_COUNT = 100


@dataclass(frozen=True)
class BeginnerBuffRange:
    min_level: int
    max_level: int
    helper: int
    hp: tuple[int, int, int]
    mp: tuple[int, int, int]
    absorb: tuple[int, int, int]


BEGINNER_BUFF_RANGES = (
    BeginnerBuffRange(1, 20, 1, (50, 60, 70), (50, 60, 70), (5, 7, 10)),
    BeginnerBuffRange(21, 40, 2, (50, 60, 70), (50, 60, 70), (5, 7, 10)),
    BeginnerBuffRange(
        41, 60, 3, (100, 120, 140), (100, 120, 140), (10, 15, 20)
    ),
    BeginnerBuffRange(
        61, 80, 3, (150, 180, 210), (150, 180, 210), (15, 22, 30)
    ),
    BeginnerBuffRange(
        81, 100, 3, (200, 240, 280), (200, 240, 280), (20, 30, 40)
    ),
    BeginnerBuffRange(
        101, 150, 3, (300, 360, 420), (300, 360, 420), (30, 45, 60)
    ),
    BeginnerBuffRange(
        151, 200, 3, (400, 480, 560), (400, 480, 560), (40, 60, 80)
    ),
)


@dataclass(frozen=True)
class PremiumBlessing:
    kind: str  # "beginner" | "xmas"
    end_time: int
    helper: int
    tier: int
    exp: int
    drop: int
    hp: int
    mp: int
    absorption: int
    minutes: int

    def active(self, now: int) -> bool:
        return self.end_time > now

    def remaining(self, now: int) -> int:
        return max(0, self.end_time - now)

    @property
    def info_word(self) -> int:
        return (
            (self.helper & 0xFF)
            | ((self.tier & 0xFF) << 8)
            | ((self.exp & 0xFF) << 16)
            | ((self.drop & 0xFF) << 24)
        )

    @property
    def hp_mp_word(self) -> int:
        return (self.hp & 0xFFFF) | ((self.mp & 0xFFFF) << 16)

    @property
    def absorb_word(self) -> int:
        return (self.absorption & 0xFFFF) | ((self.minutes & 0xFFFF) << 16)

    @property
    def helper_name(self) -> str:
        if 0 <= self.helper < len(BEGINNER_BUFF_HELPERS):
            return BEGINNER_BUFF_HELPERS[self.helper]
        return "Helper"

    @property
    def tier_name(self) -> str:
        if 0 <= self.tier < len(BEGINNER_BUFF_TIER_NAMES):
            return BEGINNER_BUFF_TIER_NAMES[self.tier]
        return "kind"

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "end_time": self.end_time,
            "helper": self.helper,
            "helper_name": self.helper_name,
            "tier": self.tier,
            "tier_name": self.tier_name,
            "exp": self.exp,
            "drop": self.drop,
            "hp": self.hp,
            "mp": self.mp,
            "absorption": self.absorption,
            "minutes": self.minutes,
            "info": self.info_word,
            "hp_mp": self.hp_mp_word,
            "absorb": self.absorb_word,
        }


@dataclass(frozen=True)
class BeginnerVisit:
    status: str  # "ok" | "already" | "level"
    blessing: PremiumBlessing | None
    day_word: int


def beginner_buff_range(level: int) -> BeginnerBuffRange | None:
    for entry in BEGINNER_BUFF_RANGES:
        if entry.min_level <= level <= entry.max_level:
            return entry
    return None


def local_day(epoch: int) -> int:
    """Local calendar day as days since epoch (noon DST-safe, as legacy)."""
    tm = time.localtime(int(epoch))
    noon = time.struct_time(
        (
            tm.tm_year,
            tm.tm_mon,
            tm.tm_mday,
            12,
            0,
            0,
            tm.tm_wday,
            tm.tm_yday,
            -1,
        )
    )
    return int(time.mktime(noon) // 86400)


def make_blessing(
    kind: str,
    *,
    range_entry: BeginnerBuffRange,
    tier_index: int,
    minutes: int,
    exp: int,
    drop: int,
    now: int,
) -> PremiumBlessing:
    tier = tier_index + 1
    return PremiumBlessing(
        kind=kind,
        end_time=int(now) + int(minutes) * 60,
        helper=range_entry.helper,
        tier=tier,
        exp=exp,
        drop=drop,
        hp=range_entry.hp[tier_index],
        mp=range_entry.mp[tier_index],
        absorption=range_entry.absorb[tier_index],
        minutes=minutes,
    )


def beginner_visit(
    level: int, previous_day_word: int, now: int
) -> BeginnerVisit:
    range_entry = beginner_buff_range(level)
    if range_entry is None:
        return BeginnerVisit("level", None, previous_day_word)
    today = local_day(now)
    last_day = previous_day_word & 0xFFFFFF
    streak = (previous_day_word >> 24) & 0xFF
    if last_day == today:
        return BeginnerVisit("already", None, previous_day_word)
    if last_day + 1 == today:
        streak += 1
    else:
        streak = 1
    streak = max(1, min(BEGINNER_BUFF_MAX_STREAK, streak))
    tier_index = streak - 1
    blessing = make_blessing(
        "beginner",
        range_entry=range_entry,
        tier_index=tier_index,
        minutes=BEGINNER_BUFF_MINUTES[tier_index],
        exp=BEGINNER_BUFF_EXP[tier_index],
        drop=BEGINNER_BUFF_DROP,
        now=now,
    )
    day_word = (today & 0xFFFFFF) | ((streak & 0xFF) << 24)
    return BeginnerVisit("ok", blessing, day_word)


def gm_beginner_day_word(days: int, now: int) -> int:
    days = max(0, min(BEGINNER_BUFF_MAX_STREAK, int(days)))
    if days <= 0:
        return 0
    return ((local_day(now) - 1) & 0xFFFFFF) | ((days & 0xFF) << 24)


def xmas_hat_blessing(level: int, now: int) -> PremiumBlessing:
    clamped = max(1, min(200, int(level)))
    range_entry = beginner_buff_range(clamped)
    assert range_entry is not None
    return make_blessing(
        "xmas",
        range_entry=range_entry,
        tier_index=XMAS_HAT_TIER - 1,
        minutes=XMAS_HAT_MINUTES,
        exp=BEGINNER_BUFF_EXP[XMAS_HAT_TIER - 1],
        drop=BEGINNER_BUFF_DROP,
        now=now,
    )


def blessing_from_fields(
    kind: str,
    *,
    end_time: int,
    info: int,
    hp_mp: int,
    absorb: int,
) -> PremiumBlessing | None:
    if not end_time:
        return None
    helper = info & 0xFF
    tier = (info >> 8) & 0xFF
    exp = (info >> 16) & 0xFF
    drop = (info >> 24) & 0xFF
    if helper < 1 or helper > 3 or tier < 1 or tier > 3:
        return None
    hp = hp_mp & 0xFFFF
    mp = (hp_mp >> 16) & 0xFFFF
    absorption = absorb & 0xFFFF
    minutes = (absorb >> 16) & 0xFFFF
    return PremiumBlessing(
        kind=kind,
        end_time=int(end_time),
        helper=helper,
        tier=tier,
        exp=exp,
        drop=drop,
        hp=hp,
        mp=mp,
        absorption=absorption,
        minutes=minutes,
    )


def bonus_exp_percent(
    beginner: PremiumBlessing | None,
    xmas: PremiumBlessing | None,
    now: int,
) -> int:
    total = 0
    if beginner is not None and beginner.active(now):
        total += beginner.exp
    if xmas is not None and xmas.active(now):
        total += xmas.exp
    return total


def bonus_drop_percent(
    beginner: PremiumBlessing | None,
    xmas: PremiumBlessing | None,
    now: int,
) -> int:
    total = 0
    if beginner is not None and beginner.active(now):
        total += beginner.drop
    if xmas is not None and xmas.active(now):
        total += xmas.drop
    return total


def buff_command_values(
    blessing: PremiumBlessing | None, now: int
) -> tuple[int, int, int, int]:
    if blessing is None or not blessing.active(now):
        return (0, 0, 0, 0)
    return (
        blessing.remaining(now),
        blessing.info_word,
        blessing.hp_mp_word,
        blessing.absorb_word,
    )


def combat_window_open(last_monster_hit_time: int, now: int) -> bool:
    """True while the player is still inside the 5 min post-hit window."""
    return (
        last_monster_hit_time > 0
        and 0 <= int(now) - int(last_monster_hit_time) < COMBAT_PAUSE_SECONDS
    )


def pause_reason(
    remaining: int,
    manual_pause: bool,
    in_city: bool,
    last_monster_hit_time: int,
    now: int,
) -> str:
    """Returns '' while counting, else expired/manual/city/no_combat/idle."""
    if remaining <= 0:
        return "expired"
    if manual_pause:
        return "manual"
    if in_city:
        return "city"
    if last_monster_hit_time <= 0:
        return "no_combat"
    if not combat_window_open(last_monster_hit_time, now):
        return "idle"
    return ""


def buff_status_payload(
    kind: str,
    *,
    remaining: int,
    info: int,
    hp_mp: int,
    absorb: int,
    manual_pause: bool,
    in_city: bool,
    last_monster_hit_time: int,
    now: int,
) -> dict[str, object]:
    remaining = max(0, int(remaining))
    reason = pause_reason(
        remaining,
        manual_pause,
        in_city,
        last_monster_hit_time,
        now,
    )
    blessing = blessing_from_fields(
        kind,
        end_time=int(now) + remaining,
        info=info,
        hp_mp=hp_mp,
        absorb=absorb,
    )
    payload: dict[str, object] = {
        "kind": kind,
        "active": remaining > 0,
        "remaining_seconds": remaining,
        "running": remaining > 0 and reason == "",
        "paused_reason": reason or "none",
        "manual_paused": bool(manual_pause),
        "in_city": bool(in_city),
        "last_monster_hit_time": int(last_monster_hit_time),
        "helper": 0,
        "helper_name": "",
        "tier": 0,
        "tier_name": "",
        "exp": 0,
        "drop": 0,
        "hp": 0,
        "mp": 0,
        "absorption": 0,
        "minutes": 0,
    }
    if blessing is not None:
        payload.update(
            {
                "helper": blessing.helper,
                "helper_name": blessing.helper_name,
                "tier": blessing.tier,
                "tier_name": blessing.tier_name,
                "exp": blessing.exp,
                "drop": blessing.drop,
                "hp": blessing.hp,
                "mp": blessing.mp,
                "absorption": blessing.absorption,
                "minutes": blessing.minutes,
            }
        )
    return payload


__all__ = [
    "BEGINNER_BUFF_DROP",
    "BEGINNER_BUFF_EVENT_CODE",
    "BEGINNER_BUFF_EXP",
    "BEGINNER_BUFF_HELPERS",
    "BEGINNER_BUFF_MAX_STREAK",
    "BEGINNER_BUFF_MINUTES",
    "BEGINNER_BUFF_RANGES",
    "BEGINNER_BUFF_TIER_NAMES",
    "XMAS_HAT_DROP_CHANCE",
    "XMAS_HAT_ITEM_CODE",
    "XMAS_HAT_ITEM_CODES",
    "XMAS_HAT_MINUTES",
    "XMAS_HAT_TIER",
    "XMAS_HAT_USE_POTION_COUNT",
    "BeginnerBuffRange",
    "BeginnerVisit",
    "PremiumBlessing",
    "beginner_buff_range",
    "beginner_visit",
    "blessing_from_fields",
    "bonus_drop_percent",
    "bonus_exp_percent",
    "buff_command_values",
    "gm_beginner_day_word",
    "local_day",
    "make_blessing",
    "xmas_hat_blessing",
    "COMBAT_PAUSE_SECONDS",
    "buff_status_payload",
    "combat_window_open",
    "pause_reason",
]
