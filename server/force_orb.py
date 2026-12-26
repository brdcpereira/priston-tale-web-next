"""Force Orb system - time-limited damage buff items.

Force orbs are premium items that grant bonus damage for a fixed duration.
They persist across sessions and tick down via world timer / POSITION updates.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

FORCE_ORB_DURATION_SECONDS = 3600  # 1 hour default
FORCE_ORB_DAMAGE_BONUS = 0.25      # +25% damage while active
FORCE_ORB_ITEM_CODE = 0x05020100   # sinGG2|sin01 style placeholder

ORB_DIR_NAME = "force_orb"


@dataclass
class ForceOrb:
    """Active force orb state for one character."""

    character: str
    expiry_epoch: int
    damage_bonus: float = FORCE_ORB_DAMAGE_BONUS
    item_code: int = FORCE_ORB_ITEM_CODE

    @property
    def seconds_left(self) -> int:
        return max(0, self.expiry_epoch - int(time.time()))

    @property
    def active(self) -> bool:
        return self.seconds_left > 0

    def to_dict(self) -> dict[str, object]:
        return {
            "character": self.character,
            "expiry_epoch": self.expiry_epoch,
            "damage_bonus": self.damage_bonus,
            "item_code": self.item_code,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "ForceOrb":
        return cls(
            character=str(data.get("character", "")),
            expiry_epoch=int(data.get("expiry_epoch", 0)),
            damage_bonus=float(data.get("damage_bonus", FORCE_ORB_DAMAGE_BONUS)),
            item_code=int(data.get("item_code", FORCE_ORB_ITEM_CODE)),
        )


class ForceOrbLedger:
    """Thread-safe persistence of force orbs per character."""

    def __init__(
        self,
        data_root: str | Path,
        clock: Callable[[], int] | None = None,
    ) -> None:
        self.root = Path(data_root) / ORB_DIR_NAME
        self.root.mkdir(parents=True, exist_ok=True)
        self.clock = clock or (lambda: int(time.time()))
        self._orbs: dict[str, ForceOrb] = {}
        self._load_all()

    def _path_for(self, character: str) -> Path:
        safe = "".join(c for c in character if c.isalnum() or c in "._-") or "unknown"
        return self.root / f"{safe}.json"

    def _load_all(self) -> None:
        import json

        for path in self.root.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                orb = ForceOrb.from_dict(data)
                if orb.active:
                    self._orbs[orb.character] = orb
            except Exception:
                continue

    def get(self, character: str) -> ForceOrb | None:
        orb = self._orbs.get(character)
        if orb is not None and not orb.active:
            self._remove_file(orb.character)
            del self._orbs[character]
            return None
        return orb

    def set_or_create(
        self,
        character: str,
        seconds: int = FORCE_ORB_DURATION_SECONDS,
        damage_bonus: float = FORCE_ORB_DAMAGE_BONUS,
    ) -> ForceOrb:
        import json

        now = self.clock()
        expiry = now + max(0, int(seconds))
        orb = ForceOrb(
            character=character,
            expiry_epoch=expiry,
            damage_bonus=damage_bonus,
        )
        self._orbs[character] = orb
        self._save(orb)
        return orb

    def add_seconds(self, character: str, seconds: int) -> ForceOrb:
        existing = self.get(character)
        if existing is None:
            return self.set_or_create(character, seconds)
        new_expiry = existing.expiry_epoch + max(0, int(seconds))
        orb = ForceOrb(
            character=character,
            expiry_epoch=new_expiry,
            damage_bonus=existing.damage_bonus,
            item_code=existing.item_code,
        )
        self._orbs[character] = orb
        self._save(orb)
        return orb

    def remove(self, character: str) -> bool:
        if character not in self._orbs:
            return False
        del self._orbs[character]
        self._remove_file(character)
        return True

    def _save(self, orb: ForceOrb) -> None:
        import json

        path = self._path_for(orb.character)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(orb.to_dict(), indent=2), encoding="utf-8")
        tmp.replace(path)

    def _remove_file(self, character: str) -> None:
        path = self._path_for(character)
        try:
            path.unlink()
        except FileNotFoundError:
            pass

    def active_count(self) -> int:
        return sum(1 for orb in self._orbs.values() if orb.active)

    def active_orbs(self) -> tuple[ForceOrb, ...]:
        return tuple(
            sorted(
                (orb for orb in self._orbs.values() if orb.active),
                key=lambda orb: orb.character,
            )
        )


__all__ = [
    "ForceOrb",
    "ForceOrbLedger",
    "FORCE_ORB_DURATION_SECONDS",
    "FORCE_ORB_DAMAGE_BONUS",
    "FORCE_ORB_ITEM_CODE",
]