"""Progressão de prestígio (novo game) depois do nível máximo.

O cliente controla o level-up; o servidor só observa o record. Ao chegar no
nível 1000 e voltar ao nível 1, o prestígio sobe, tudo é mantido (itens, conta,
mapas, quests e skills) e o ciclo recomeça. O estado fica em
``DataServer/prestige/<personagem>.json``.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, replace
from typing import Callable

from .storage import GameStorage, validate_character_name

LOG = logging.getLogger("priston.progress")

LEVEL_MAX = 1000
PRESTIGE_LEVEL = LEVEL_MAX


def _int(value: object, default: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return value


@dataclass(frozen=True)
class PrestigeState:
    prestige: int = 0
    max_level: int = 0
    exp: int = 0
    last_level: int = 0

    @property
    def unlocked(self) -> bool:
        return self.prestige > 0

    def unlocks(self) -> dict[str, bool]:
        unlocked = self.unlocked
        return {
            "maps": unlocked,
            "quests": unlocked,
            "skills": unlocked,
        }

    def to_dict(self) -> dict[str, object]:
        return {
            "version": 1,
            "prestige": self.prestige,
            "max_level": self.max_level,
            "exp": self.exp,
            "last_level": self.last_level,
        }

    @classmethod
    def from_dict(cls, data: object) -> PrestigeState:
        if not isinstance(data, dict):
            return cls()
        return cls(
            prestige=max(0, _int(data.get("prestige"))),
            max_level=min(
                LEVEL_MAX, max(0, _int(data.get("max_level")))
            ),
            exp=max(0, _int(data.get("exp"))),
            last_level=min(
                LEVEL_MAX, max(0, _int(data.get("last_level")))
            ),
        )


@dataclass(frozen=True)
class PrestigeEvent:
    character: str
    prestige: int
    previous_max: int
    timestamp: float


class PrestigeLedger:
    """Observa níveis por personagem e contabiliza prestígios."""

    def __init__(
        self,
        storage: GameStorage,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.storage = storage
        self._clock = clock
        self._lock = threading.Lock()

    def load(self, character: str) -> PrestigeState:
        return PrestigeState.from_dict(
            self.storage.load_prestige(character)
        )

    def save(self, character: str, state: PrestigeState) -> bool:
        return self.storage.save_prestige(character, state.to_dict())

    def observe(
        self, character: str, level: int, exp: int = 0
    ) -> PrestigeEvent | None:
        if not character or level < 0:
            return None
        if not validate_character_name(character):
            return None
        with self._lock:
            state = self.load(character)
            if state.max_level >= PRESTIGE_LEVEL and level == 1:
                event = PrestigeEvent(
                    character=character,
                    prestige=state.prestige + 1,
                    previous_max=state.max_level,
                    timestamp=self._clock(),
                )
                updated = PrestigeState(
                    prestige=event.prestige,
                    max_level=1,
                    exp=max(0, exp),
                    last_level=1,
                )
                self.save(character, updated)
                LOG.warning(
                    "prestige character=%s count=%d previous_max=%d",
                    character,
                    event.prestige,
                    event.previous_max,
                )
                return event
            capped = min(level, LEVEL_MAX)
            if capped > state.max_level:
                state = replace(
                    state,
                    max_level=capped,
                    last_level=capped,
                    exp=max(0, exp),
                )
                self.save(character, state)
            elif level != state.last_level:
                state = replace(state, last_level=level)
                self.save(character, state)
            return None
