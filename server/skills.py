"""Skill system - character skills, tiers, cooldowns and usage tracking.

Skills are grouped in tiers (1-5). Each skill has:
- code: unique numeric identifier
- name: display name
- tier: skill tier (1-5)
- level_required: character level needed to learn
- sp_cost: skill points required to learn/upgrade
- cooldown_seconds: minimum time between uses
- max_rank: maximum skill rank (usually 10)
- damage_multiplier: base damage multiplier
- description: human-readable description
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

MAX_SKILL_TIER = 5
MAX_POINTS_PER_SKILL = 10
MAX_TIER5_SLOTS = 21  # includes normal attack


@dataclass(frozen=True)
class SkillDefinition:
    """Immutable skill template."""

    code: int
    name: str
    tier: int = 1
    level_required: int = 1
    sp_cost: int = 1
    cooldown_seconds: int = 0
    max_rank: int = 10
    damage_multiplier: float = 1.0
    description: str = ""

    def __post_init__(self) -> None:
        if not 1 <= self.tier <= MAX_SKILL_TIER:
            raise ValueError(f"skill tier must be 1..{MAX_SKILL_TIER}")
        if not 1 <= self.max_rank <= MAX_POINTS_PER_SKILL:
            raise ValueError(f"skill max rank must be 1..{MAX_POINTS_PER_SKILL}")


@dataclass
class SkillInstance:
    """A skill learned by a character."""

    code: int
    rank: int = 0
    last_used_epoch: int = 0

    def can_use(self, now: int) -> bool:
        definition = SKILL_REGISTRY.get(self.code)
        if definition is None:
            return False
        if definition.cooldown_seconds <= 0:
            return True
        return now - self.last_used_epoch >= definition.cooldown_seconds

    def use(self, now: int) -> None:
        self.last_used_epoch = now

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "rank": self.rank,
            "last_used_epoch": self.last_used_epoch,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "SkillInstance":
        return cls(
            code=int(data.get("code", 0)),
            rank=int(data.get("rank", 0)),
            last_used_epoch=int(data.get("last_used_epoch", 0)),
        )


# Default skill registry - populated from game data
SKILL_REGISTRY: dict[int, SkillDefinition] = {}


def register_skill(definition: SkillDefinition) -> None:
    """Register a skill definition in the global registry."""
    SKILL_REGISTRY[definition.code] = definition


def get_skill(code: int) -> SkillDefinition | None:
    """Look up a skill definition by code."""
    return SKILL_REGISTRY.get(code)


# Register some default Priston Tale skills
_default_skills = [
    # Tier 1 - Warrior
    SkillDefinition(0x01010101, "Slash", tier=1, level_required=1, sp_cost=1, cooldown_seconds=2, max_rank=10, damage_multiplier=1.1, description="Basic sword slash"),
    SkillDefinition(0x01010102, "Power Strike", tier=1, level_required=10, sp_cost=3, cooldown_seconds=5, max_rank=10, damage_multiplier=1.5, description="Heavy strike with increased damage"),
    # Tier 1 - Mage
    SkillDefinition(0x01020101, "Fire Bolt", tier=1, level_required=1, sp_cost=1, cooldown_seconds=2, max_rank=10, damage_multiplier=1.2, description="Basic fire projectile"),
    SkillDefinition(0x01020102, "Heal", tier=1, level_required=5, sp_cost=2, cooldown_seconds=10, max_rank=10, damage_multiplier=0.0, description="Restore HP"),
    # Tier 2
    SkillDefinition(0x01010201, "Whirlwind", tier=2, level_required=30, sp_cost=5, cooldown_seconds=8, max_rank=10, damage_multiplier=2.0, description="Spin attack hitting all nearby enemies"),
    SkillDefinition(0x01020201, "Fireball", tier=2, level_required=30, sp_cost=5, cooldown_seconds=8, max_rank=10, damage_multiplier=2.2, description="Large fire explosion"),
    # Tier 3
    SkillDefinition(0x01010301, "Critical Strike", tier=3, level_required=55, sp_cost=8, cooldown_seconds=12, max_rank=10, damage_multiplier=3.0, description="High critical hit chance"),
    SkillDefinition(0x01020301, "Meteor", tier=3, level_required=55, sp_cost=10, cooldown_seconds=15, max_rank=10, damage_multiplier=4.0, description="Call down a meteor strike"),
    # Tier 4
    SkillDefinition(0x01010401, "Dragon Slash", tier=4, level_required=70, sp_cost=12, cooldown_seconds=20, max_rank=10, damage_multiplier=5.0, description="Devastating dragon-imbued slash"),
    SkillDefinition(0x01020401, "Chain Lightning", tier=4, level_required=70, sp_cost=15, cooldown_seconds=25, max_rank=10, damage_multiplier=4.5, description="Lightning that chains between enemies"),
    # Tier 5
    SkillDefinition(0x01010501, "Ultimate Sword", tier=5, level_required=80, sp_cost=20, cooldown_seconds=60, max_rank=10, damage_multiplier=8.0, description="Ultimate warrior technique"),
    SkillDefinition(0x01020501, "Mana Storm", tier=5, level_required=80, sp_cost=25, cooldown_seconds=90, max_rank=10, damage_multiplier=10.0, description="Storm of pure mana"),
]

for _skill in _default_skills:
    register_skill(_skill)


__all__ = [
    "SkillDefinition",
    "SkillInstance",
    "MAX_SKILL_TIER",
    "MAX_POINTS_PER_SKILL",
    "MAX_TIER5_SLOTS",
    "SKILL_REGISTRY",
    "register_skill",
    "get_skill",
]