"""Monstros de um campo: nomes do ``.spm`` resolvidos nos ``.inf``.

O ``.spm`` lista os monstros pelo nome de exibição (coreano) e uma
frequência relativa; o ``.inf`` de cada monstro traz os atributos. Este
módulo indexa os ``.inf`` por nome coreano e inglês e junta as duas coisas,
mantendo os nomes que não foram encontrados para o relatório.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Sequence

from .field_info import MonsterSpawnConfig, load_monster_spawn_config
from .npc_info import (
    NAME_EN_KEY,
    NAME_KEY,
    decode_inf,
    parse_inf_entries,
    parse_monster_inf,
)
from .world import NpcDefinition, WorldSpawner

FONE = 256
ITEM_SET_DIST = 24
ITEM_SETTING_POSITIONS = (
    (0, -ITEM_SET_DIST),
    (ITEM_SET_DIST, -ITEM_SET_DIST),
    (ITEM_SET_DIST, 0),
    (ITEM_SET_DIST, ITEM_SET_DIST),
    (0, ITEM_SET_DIST),
    (-ITEM_SET_DIST, ITEM_SET_DIST),
    (-ITEM_SET_DIST, 0),
    (-ITEM_SET_DIST, -ITEM_SET_DIST),
)


class MonsterCatalog:
    """Índice de definições ``.inf`` por nome coreano e inglês."""

    def __init__(
        self, definitions: dict[str, NpcDefinition] | None = None
    ) -> None:
        self._definitions = definitions or {}

    @classmethod
    def from_directory(
        cls, path: str | Path, *, encoding: str | None = None
    ) -> "MonsterCatalog":
        directory = Path(path)
        catalog: dict[str, NpcDefinition] = {}
        if not directory.is_dir():
            return cls(catalog)
        for file in sorted(directory.iterdir()):
            if not file.is_file() or file.suffix.casefold() != ".inf":
                continue
            try:
                text = decode_inf(file.read_bytes(), encoding)
            except OSError:
                continue
            entries = parse_inf_entries(text)
            definition = parse_monster_inf(text)
            for key in (NAME_KEY, NAME_EN_KEY):
                values = entries.get(key)
                name = " ".join(values[0]) if values else ""
                if name:
                    catalog.setdefault(name.casefold(), definition)
        return cls(catalog)

    def __len__(self) -> int:
        return len(self._definitions)

    def get(self, name: str) -> NpcDefinition | None:
        return self._definitions.get(name.casefold())


@dataclass(frozen=True)
class FieldMonster:
    name: str
    definition: NpcDefinition | None
    frequency: int = 1


@dataclass(frozen=True)
class FieldLeader:
    name: str
    definition: NpcDefinition | None
    escort: str
    escort_definition: NpcDefinition | None
    escort_count: int
    hours: tuple[int, ...]


@dataclass(frozen=True)
class FieldMonsters:
    spawn: MonsterSpawnConfig
    monsters: tuple[FieldMonster, ...]
    leaders: tuple[FieldLeader, ...]

    @property
    def missing(self) -> tuple[str, ...]:
        names: list[str] = []
        for entry in self.monsters:
            if entry.definition is None:
                names.append(entry.name)
        for leader in self.leaders:
            if leader.definition is None:
                names.append(leader.name)
            if leader.escort_definition is None:
                names.append(leader.escort)
        return tuple(names)

    @property
    def total_frequency(self) -> int:
        return sum(
            max(0, entry.frequency)
            for entry in self.monsters
            if entry.definition is not None
        )

    def _respawn_for(self, definition: NpcDefinition) -> int:
        if self.spawn.respawn_seconds > 0:
            return self.spawn.respawn_seconds
        return definition.respawn_seconds

    def _weighted(self) -> list[tuple[NpcDefinition, int]]:
        return [
            (entry.definition, max(0, entry.frequency))
            for entry in self.monsters
            if entry.definition is not None
        ]

    def choose(self, rng: random.Random) -> NpcDefinition | None:
        """Sorteia um monstro pela frequência do ``.spm``."""
        entries = self._weighted()
        if not entries:
            return None
        total = sum(weight for _definition, weight in entries)
        if total <= 0:
            return entries[rng.randrange(len(entries))][0]
        roll = rng.randrange(total)
        for definition, weight in entries:
            if roll < weight:
                return definition
            roll -= weight
        return entries[-1][0]

    def counts(
        self, maximum: int | None = None
    ) -> tuple[tuple[NpcDefinition, int], ...]:
        """Distribui o máximo simultâneo de monstros pelas frequências."""
        entries = self._weighted()
        if not entries:
            return ()
        total = sum(weight for _definition, weight in entries)
        if total <= 0:
            entries = [(definition, 1) for definition, _w in entries]
            total = len(entries)
        limit = self.spawn.limit_max if maximum is None else maximum
        if limit <= 0:
            limit = total
        if limit < len(entries):
            order = sorted(
                range(len(entries)),
                key=lambda index: (-entries[index][1], index),
            )[:limit]
            return tuple((entries[index][0], 1) for index in order)
        shares = [
            max(1, limit * weight // total)
            for _definition, weight in entries
        ]
        while sum(shares) > limit:
            index = max(range(len(shares)), key=lambda i: shares[i])
            if shares[index] <= 1:
                break
            shares[index] -= 1
        while sum(shares) < limit:
            index = max(
                range(len(entries)), key=lambda i: entries[i][1]
            )
            shares[index] += 1
        return tuple(
            (definition, share)
            for (definition, _weight), share in zip(entries, shares)
            if share
        )

    def _definition_stream(
        self, regular_count: int
    ) -> list[NpcDefinition]:
        result: list[NpcDefinition] = []
        for definition, count in self.counts(regular_count):
            result.extend(definition for _index in range(count))
        for leader in self.leaders:
            if leader.definition is None:
                continue
            result.append(leader.definition)
            if leader.escort_definition is not None:
                result.extend(
                    leader.escort_definition
                    for _index in range(max(0, leader.escort_count))
                )
        return result

    def _at_points(
        self,
        positions: Sequence[tuple[int, int, int]],
        maximum: int | None,
    ) -> tuple[NpcDefinition, ...]:
        if not positions:
            return ()
        open_limit = (
            self.spawn.spawn_count
            if self.spawn.spawn_count > 0
            else 3
        )
        capacity = len(positions) * open_limit
        limit = self.spawn.limit_max if maximum is None else maximum
        if limit <= 0:
            limit = min(10, capacity)
        regular_count = min(limit, capacity)
        definitions = self._definition_stream(regular_count)
        result: list[NpcDefinition] = []
        for index, definition in enumerate(definitions):
            point_index = index % len(positions)
            rank = index // len(positions)
            px, py, pz = positions[point_index]
            if rank > 0:
                dx, dz = ITEM_SETTING_POSITIONS[
                    (rank - 1) % len(ITEM_SETTING_POSITIONS)
                ]
                px += dx * 4 * FONE
                pz += dz * 4 * FONE
            result.append(
                replace(
                    definition,
                    spawn_offset=(px, py, pz),
                    fixed_position=True,
                    global_scope=False,
                    respawn_seconds=self._respawn_for(definition),
                )
            )
        return tuple(result)

    def spawn_definitions(
        self,
        maximum: int | None = None,
        spacing: int = 300,
        *,
        positions: Sequence[tuple[int, int, int]] | None = None,
    ) -> tuple[NpcDefinition, ...]:
        """Definições prontas para o catálogo do mundo.

        Com ``positions`` (pontos ``.spp`` já em coordenadas de mundo) os
        monstros ficam em posições absolutas, reproduzindo
        ``SetStartPosChar``/``SetStartPosNearChar`` do C++
        (``StartPoint.x * fONE`` e ``ptItemSettingPosi * 4 * fONE``).
        Sem ``positions`` mantém o anel relativo usado por testes/legado.
        """
        if positions is not None:
            return self._at_points(positions, maximum)
        result: list[NpcDefinition] = []
        slot = 0
        for definition, count in self.counts(maximum):
            for _index in range(count):
                angle = slot * (math.pi / 8)
                radius = spacing * (1 + slot // 16)
                result.append(
                    replace(
                        definition,
                        spawn_offset=(
                            int(math.cos(angle) * radius),
                            0,
                            int(math.sin(angle) * radius),
                        ),
                        global_scope=False,
                        respawn_seconds=self._respawn_for(definition),
                    )
                )
                slot += 1
        for leader in self.leaders:
            if leader.definition is None:
                continue
            group = [leader.definition]
            if leader.escort_definition is not None:
                group.extend(
                    leader.escort_definition
                    for _index in range(max(0, leader.escort_count))
                )
            for definition in group:
                angle = slot * (math.pi / 8)
                radius = spacing * (1 + slot // 16)
                result.append(
                    replace(
                        definition,
                        spawn_offset=(
                            int(math.cos(angle) * radius),
                            0,
                            int(math.sin(angle) * radius),
                        ),
                        global_scope=False,
                        respawn_seconds=self._respawn_for(definition),
                    )
                )
                slot += 1
        return tuple(result)


    def to_spawner(self) -> WorldSpawner:
        """Spawner contínuo com o limite/intervalo/lote do ``.spm``."""
        entries = tuple(
            (entry.definition, max(0, entry.frequency))
            for entry in self.monsters
            if entry.definition is not None and entry.frequency > 0
        ) + tuple(
            (leader.definition, 1)
            for leader in self.leaders
            if leader.definition is not None
        )
        return WorldSpawner(
            monsters=entries,
            limit_max=self.spawn.limit_max,
            interval_min=self.spawn.interval_min,
            interval_max=self.spawn.interval_max,
            batch=max(1, self.spawn.spawn_count),
        )


def load_field_monsters(
    spm_path: str | Path,
    catalog: MonsterCatalog,
    *,
    encoding: str | None = None,
) -> FieldMonsters:
    spawn = load_monster_spawn_config(spm_path, encoding=encoding)
    return FieldMonsters(
        spawn=spawn,
        monsters=tuple(
            FieldMonster(
                entry.name,
                catalog.get(entry.name),
                entry.frequency,
            )
            for entry in spawn.monsters
        ),
        leaders=tuple(
            FieldLeader(
                entry.name,
                catalog.get(entry.name),
                entry.escort,
                catalog.get(entry.escort),
                entry.escort_count,
                entry.hours,
            )
            for entry in spawn.leaders
        ),
    )


__all__ = [
    "FieldLeader",
    "FieldMonster",
    "FieldMonsters",
    "MonsterCatalog",
    "load_field_monsters",
]
