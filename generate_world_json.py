#!/usr/bin/env python3
"""Gera world.json a partir dos arquivos de campo (.spc/.spm) do GameServer.

Lê todos os mapas listados em FIELD_NAMES, extrai NPCs fixos do .spc e
configurações de monstros do .spm, e escreve um world.json compatível com
server/world.py (NpcDefinition.from_dict / parse_world_catalog).
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))

from server.field_catalog import load_field_npcs, placed_definitions
from server.field_info import load_start_points
from server.field_map import FIELD_NAMES, field_area, field_files
from server.field_monsters import FONE, MonsterCatalog, load_field_monsters
from server.stage_height import load_stage_smd, stage_index
from server.world import NpcDefinition, world_catalog_to_json

GAME_SERVER_ROOT = Path(__file__).resolve().parent / "[project]" / "dist" / "server" / "GameServer"
OUTPUT_PATH = Path(__file__).resolve().parent / "[project]" / "dist" / "server" / "DataServer" / "world.json"


def build_catalog(
    root: str | Path | None = None,
    field_names: Sequence[str] | None = None,
) -> tuple[NpcDefinition, ...]:
    """Constrói o catálogo mundial a partir de todos os campos."""
    game_root = GAME_SERVER_ROOT if root is None else Path(root)
    catalog = MonsterCatalog.from_directory(game_root / "Monster")
    stage_root = game_root.parent / "Field"
    stages = stage_index(stage_root)
    npcs: list[NpcDefinition] = []
    areas: list[tuple[int, str]] = []
    if field_names is None:
        areas = list(enumerate(FIELD_NAMES))
    else:
        for name in field_names:
            area_index = field_area(name)
            if area_index is None:
                print(
                    f"AVISO: mapa desconhecido ignorado: {name}",
                    file=sys.stderr,
                )
                continue
            areas.append((area_index, name))

    for area_index, field_name in areas:
        files = field_files(game_root, area_index)
        spc_path = files.get("spc")
        spm_path = files.get("spm")
        npc_count = 0
        monster_count = 0

        if spc_path is not None:
            try:
                placed = load_field_npcs(spc_path, game_root)
                entries = placed_definitions(placed, area=area_index)
            except Exception as exc:  # noqa: BLE001
                print(f"AVISO: falha ao ler {spc_path}: {exc}", file=sys.stderr)
                entries = ()
            npcs.extend(entries)
            npc_count = len(entries)

        points = ()
        if "spp" in files:
            try:
                points = load_start_points(files["spp"])
            except (OSError, ValueError) as exc:
                print(
                    f"AVISO: falha ao ler {files['spp']}: {exc}",
                    file=sys.stderr,
                )
        if spm_path is not None:
            try:
                plan = load_field_monsters(spm_path, catalog)
                positions: tuple[tuple[int, int, int], ...] = ()
                if points:
                    height_map = None
                    stage_path = stages.get(field_name.casefold())
                    if stage_path is not None:
                        try:
                            height_map = load_stage_smd(stage_path)
                        except (OSError, ValueError) as exc:
                            print(
                                f"AVISO: falha ao ler {stage_path}: {exc}",
                                file=sys.stderr,
                            )
                    resolved: list[tuple[int, int, int]] = []
                    for point in points:
                        x = point.x * FONE
                        z = point.z * FONE
                        height = (
                            height_map.height_at(x, z)
                            if height_map is not None
                            else None
                        )
                        y = height - 2 * FONE if height is not None else 0
                        resolved.append((x, y, z))
                    positions = tuple(resolved)
                definitions = tuple(
                    replace(definition, area=area_index)
                    for definition in plan.spawn_definitions(
                        positions=positions
                    )
                )
            except Exception as exc:  # noqa: BLE001
                print(f"AVISO: falha ao ler {spm_path}: {exc}", file=sys.stderr)
                definitions = ()
            else:
                if plan.missing:
                    print(
                        f"AVISO: monstros sem .inf em {spm_path.name}: "
                        + ", ".join(sorted(set(plan.missing))),
                        file=sys.stderr,
                    )
            npcs.extend(definitions)
            monster_count = len(definitions)

        print(
            f"  {field_name}: {npc_count} NPCs, "
            f"{monster_count} monstros (área {area_index})"
        )

    return tuple(npcs)


def main() -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    catalog = build_catalog()
    json_text = world_catalog_to_json(catalog)
    OUTPUT_PATH.write_text(json_text, encoding="utf-8")
    print(f"\nGerado {OUTPUT_PATH} com {len(catalog)} entradas")


if __name__ == "__main__":
    main()