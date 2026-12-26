"""Character skill management - learning, ranking, cooldowns."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .protocol import quest_skill_points
from .skills import (
    MAX_POINTS_PER_SKILL,
    MAX_SKILL_TIER,
    MAX_TIER5_SLOTS,
    SkillInstance,
    SKILL_REGISTRY,
    get_skill,
)

SKILL_DIR_NAME = "skills"


@dataclass
class SkillLedger:
    """Tracks learned skills, ranks and cooldowns for one character."""

    character: str
    skills: dict[int, SkillInstance] = field(default_factory=dict)
    skill_points: int = 0
    tier5_points: int = 0
    level_quest_log: int = 0

    def skill_points_available(self) -> int:
        return self.skill_points

    def tier5_points_available(self) -> int:
        return self.tier5_points

    def get_skill(self, code: int) -> SkillInstance | None:
        return self.skills.get(code)

    def skill_rank(self, code: int) -> int:
        skill = self.skills.get(code)
        return skill.rank if skill is not None else 0

    def can_learn(self, code: int, character_level: int) -> bool:
        definition = get_skill(code)
        if definition is None:
            return False
        if character_level < definition.level_required:
            return False
        if definition.tier >= MAX_SKILL_TIER:
            return self.tier5_points >= definition.sp_cost
        return self.skill_points >= definition.sp_cost

    def learn(self, code: int, character_level: int, now: int | None = None) -> bool:
        """Learn or rank up a skill. Returns True on success."""
        if now is None:
            now = int(time.time())
        definition = get_skill(code)
        if definition is None:
            return False
        if character_level < definition.level_required:
            return False

        current_rank = self.skill_rank(code)
        if current_rank >= definition.max_rank:
            return False

        if definition.tier >= MAX_SKILL_TIER:
            if self.tier5_points < definition.sp_cost:
                return False
            self.tier5_points -= definition.sp_cost
        else:
            if self.skill_points < definition.sp_cost:
                return False
            self.skill_points -= definition.sp_cost

        self.skills[code] = SkillInstance(code=code, rank=current_rank + 1, last_used_epoch=0)
        return True

    def use_skill(self, code: int, now: int) -> bool:
        """Mark a skill as used, enforcing cooldown. Returns True if usable."""
        skill = self.skills.get(code)
        if skill is None:
            return False
        definition = get_skill(code)
        if definition is None:
            return False
        if not skill.can_use(now):
            return False
        skill.use(now)
        return True

    def top_up_level_budget(
        self, character_level: int, level_quest_log: int = 0
    ) -> None:
        """Credits the legacy skill budget without revoking manual grants."""
        level = max(1, int(character_level))
        earned_regular = 0
        if level >= 10:
            earned_regular = (
                (level - 8) // 2
                + quest_skill_points(level, int(level_quest_log))
            )
        spent_regular = 0
        spent_tier5 = 0
        for code, instance in self.skills.items():
            definition = get_skill(code)
            if definition is None or instance.rank <= 0:
                continue
            cost = instance.rank * max(0, definition.sp_cost)
            if definition.tier >= MAX_SKILL_TIER:
                spent_tier5 += cost
            else:
                spent_regular += cost
        available_regular = max(0, earned_regular - spent_regular)
        if self.skill_points < available_regular:
            self.skill_points = available_regular
        earned_elite = (level - 58) // 2 if level >= 60 else 0
        available_elite = max(0, earned_elite - spent_tier5)
        if self.tier5_points < available_elite:
            self.tier5_points = available_elite

    def add_skill_points(self, amount: int) -> None:
        self.skill_points = max(0, self.skill_points + amount)

    def add_tier5_points(self, amount: int) -> None:
        self.tier5_points = max(0, self.tier5_points + amount)

    def to_dict(self) -> dict[str, object]:
        return {
            "character": self.character,
            "skill_points": self.skill_points,
            "tier5_points": self.tier5_points,
            "level_quest_log": self.level_quest_log,
            "skills": [s.to_dict() for s in self.skills.values()],
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "SkillLedger":
        skills = {}
        for s in data.get("skills", []):
            inst = SkillInstance.from_dict(s)
            skills[inst.code] = inst
        return cls(
            character=str(data.get("character", "")),
            skills=skills,
            skill_points=int(data.get("skill_points", 0)),
            tier5_points=int(data.get("tier5_points", 0)),
            level_quest_log=int(data.get("level_quest_log", 0)),
        )


class SkillLedgerStore:
    """Thread-safe persistence of skill ledgers per character."""

    def __init__(
        self,
        data_root: str | Path,
        clock: Callable[[], int] | None = None,
    ) -> None:
        self.root = Path(data_root) / SKILL_DIR_NAME
        self.root.mkdir(parents=True, exist_ok=True)
        self.clock = clock or (lambda: int(time.time()))
        self._ledgers: dict[str, SkillLedger] = {}
        self._load_all()

    def _path_for(self, character: str) -> Path:
        safe = "".join(c for c in character if c.isalnum() or c in "._-") or "unknown"
        return self.root / f"{safe}.json"

    def _load_all(self) -> None:
        for path in self.root.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                ledger = SkillLedger.from_dict(data)
                self._ledgers[ledger.character] = ledger
            except Exception:
                continue

    def get(self, character: str) -> SkillLedger | None:
        return self._ledgers.get(character)

    def get_or_create(self, character: str) -> SkillLedger:
        ledger = self._ledgers.get(character)
        if ledger is None:
            ledger = SkillLedger(character=character)
            self._ledgers[character] = ledger
            self._save(ledger)
        return ledger

    def save(self, ledger: SkillLedger) -> None:
        self._ledgers[ledger.character] = ledger
        self._save(ledger)

    def _save(self, ledger: SkillLedger) -> None:
        path = self._path_for(ledger.character)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(ledger.to_dict(), indent=2), encoding="utf-8")
        tmp.replace(path)

    def grant_level_points(self, character: str, level: int) -> None:
        """Grant skill points for reaching a level (normal budget: (level-8)/2)."""
        ledger = self.get_or_create(character)
        points = max(0, (level - 8) // 2)
        if points > 0:
            ledger.add_skill_points(points)
            self.save(ledger)


__all__ = [
    "SkillLedger",
    "SkillLedgerStore",
    "SKILL_DIR_NAME",
]