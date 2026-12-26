"""Alturas do terreno nos arquivos de mapa legados (``.smd`` Stage).

O servidor C++ calcula a altura do chão com ``smSTAGE3D::GetFloorHeight`` ao
posicionar NPCs e monstros nos pontos ``.spp`` (``SetPosi`` zera ``Y`` e o
motor busca a altura do triângulo no mapa). Este módulo lê o ``.smd``
(versões 0.72 e 0.80, layout 32-bit dos arquivos) e responde a mesma altura
por interpolação barycêntrica, com fallback para o vértice mais próximo.

Como em ``smSTAGE3D::GetFloorHeight``, só faces cujo material tem
``SMMAT_STAT_CHECK_FACE`` (MeshState bit 0) são piso; faces de teto de mapas
Laxe Lore (``Field/LL/...``, ``VectNormal.y > 4096``) também são ignoradas.
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Sequence

SMD_HEADER_SIZE = 556
SMD_STAGE_BLOCK_SIZE = 262260
SMD_MATERIAL_GROUP_SIZE = 88
SMD_MATERIAL_SIZE = 320
SMD_MATERIAL_MESH_STATE_OFFSET = 168
SMD_VERTEX_SIZE = 28
SMD_VERTEX_OFFSET_X = 8
SMD_FACE_SIZE_V72 = 28
SMD_FACE_SIZE_V80 = 36
GRID_CELL = 1 << 14  # 64 unidades de mundo em fixed point (fONE=256)

MAGIC_V72 = b"SMD Stage data Ver 0.72"
MAGIC_V80 = b"SMD Stage data Ver 0.80"

SMMAT_STAT_CHECK_FACE = 0x00000001
LL_CEILING_NY = 4096


class StageHeightMap:
    """Malha do mapa com consulta de altura em coordenadas de mundo."""

    def __init__(
        self,
        vertices: Sequence[tuple[int, int, int]],
        faces: Sequence[tuple[int, int, int]],
        *,
        material_states: Sequence[int] | None = None,
        face_materials: Sequence[int] | None = None,
        face_normals: Sequence[tuple[int, int, int, int]] | None = None,
        no_ceilings: bool = False,
    ) -> None:
        self.vertices = tuple(vertices)
        self.faces = tuple(faces)
        self.material_states = (
            tuple(material_states) if material_states is not None else None
        )
        self.face_materials = (
            tuple(face_materials) if face_materials is not None else None
        )
        self.face_normals = (
            tuple(face_normals) if face_normals is not None else None
        )
        self.no_ceilings = bool(no_ceilings)
        self._grid: dict[tuple[int, int], list[int]] = {}
        for index, (a, b, c) in enumerate(self.faces):
            if (
                a >= len(self.vertices)
                or b >= len(self.vertices)
                or c >= len(self.vertices)
            ):
                continue
            if not self._is_floor_face(index):
                continue
            va = self.vertices[a]
            vb = self.vertices[b]
            vc = self.vertices[c]
            x0 = min(va[0], vb[0], vc[0]) // GRID_CELL
            x1 = max(va[0], vb[0], vc[0]) // GRID_CELL
            z0 = min(va[2], vb[2], vc[2]) // GRID_CELL
            z1 = max(va[2], vb[2], vc[2]) // GRID_CELL
            if (x1 - x0 + 1) * (z1 - z0 + 1) > 64:
                continue
            for cx in range(x0, x1 + 1):
                for cz in range(z0, z1 + 1):
                    self._grid.setdefault((cx, cz), []).append(index)

    def _is_floor_face(self, index: int) -> bool:
        if self.material_states is not None:
            material = (
                self.face_materials[index]
                if self.face_materials is not None
                else 0
            )
            if not 0 <= material < len(self.material_states):
                return False
            if not (
                self.material_states[material] & SMMAT_STAT_CHECK_FACE
            ):
                return False
        if self.no_ceilings and self.face_normals is not None:
            normal = self.face_normals[index]
            if normal[1] > LL_CEILING_NY:
                return False
        return True

    def height_at(self, x: int, z: int) -> int | None:
        if not self.vertices:
            return None
        best: float | None = None
        for index in self._grid.get((x // GRID_CELL, z // GRID_CELL), ()):
            a, b, c = self.faces[index]
            ax, ay, az = self.vertices[a]
            bx, by, bz = self.vertices[b]
            cx, cy, cz = self.vertices[c]
            det = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz)
            if det == 0:
                continue
            l1 = ((bz - cz) * (x - cx) + (cx - bx) * (z - cz)) / det
            l2 = ((cz - az) * (x - cx) + (ax - cx) * (z - cz)) / det
            l3 = 1.0 - l1 - l2
            if l1 < -1e-6 or l2 < -1e-6 or l3 < -1e-6:
                continue
            height = l1 * ay + l2 * by + l3 * cy
            if best is None or height > best:
                best = height
        if best is not None:
            return int(round(best))
        distance, height = min(
            (
                abs(vx - x) + abs(vz - z),
                vy,
            )
            for vx, vy, vz in self.vertices
        )
        return int(height)


def _is_ll_stage(path: Path) -> bool:
    parts = [part.casefold() for part in path.parts]
    return "ll" in parts


def parse_stage_smd(data: bytes, *, no_ceilings: bool = False) -> StageHeightMap:
    """Decodifica a malha de um arquivo ``.smd`` (Stage 0.72/0.80)."""
    is_v72 = data.startswith(MAGIC_V72)
    if not is_v72 and not data.startswith(MAGIC_V80):
        raise ValueError("unsupported stage file header")
    if len(data) < SMD_HEADER_SIZE + SMD_STAGE_BLOCK_SIZE:
        raise ValueError("stage file too short")
    n_vertex, n_face, _n_texlink, _n_light = struct.unpack_from(
        "<4i", data, SMD_HEADER_SIZE + 262196
    )
    if n_vertex < 0 or n_face < 0:
        raise ValueError("invalid stage counts")
    position = SMD_HEADER_SIZE + SMD_STAGE_BLOCK_SIZE
    material_count = struct.unpack_from("<i", data, position + 8)[0]
    if material_count < 0:
        raise ValueError("invalid material count")
    position += SMD_MATERIAL_GROUP_SIZE
    material_states: list[int] = []
    for _index in range(material_count):
        if position + SMD_MATERIAL_SIZE > len(data):
            raise ValueError("truncated material section")
        in_use = struct.unpack_from("<I", data, position)[0]
        mesh_state = struct.unpack_from(
            "<I",
            data,
            position + SMD_MATERIAL_MESH_STATE_OFFSET,
        )[0]
        material_states.append(mesh_state)
        position += SMD_MATERIAL_SIZE
        if in_use:
            if position + 4 > len(data):
                raise ValueError("truncated texture name length")
            length = struct.unpack_from("<i", data, position)[0]
            if length < 0 or position + 4 + length > len(data):
                raise ValueError("truncated texture name")
            position += 4 + length
    if position + n_vertex * SMD_VERTEX_SIZE > len(data):
        raise ValueError("truncated vertex table")
    vertices: list[tuple[int, int, int]] = []
    for index in range(n_vertex):
        offset = position + index * SMD_VERTEX_SIZE + SMD_VERTEX_OFFSET_X
        x, y, z = struct.unpack_from("<3i", data, offset)
        vertices.append((x, y, z))
    position += n_vertex * SMD_VERTEX_SIZE
    face_size = SMD_FACE_SIZE_V72 if is_v72 else SMD_FACE_SIZE_V80
    if position + n_face * face_size > len(data):
        raise ValueError("truncated face table")
    faces: list[tuple[int, int, int]] = []
    face_materials: list[int] = []
    face_normals: list[tuple[int, int, int, int]] = []
    normal_offset = 20 if is_v72 else 28
    for index in range(n_face):
        offset = position + index * face_size
        if is_v72:
            a, b, c, material = struct.unpack_from("<4H", data, offset + 8)
        else:
            a, b, c, material = struct.unpack_from("<4I", data, offset + 8)
        faces.append((a, b, c))
        face_materials.append(material)
        face_normals.append(
            struct.unpack_from("<4h", data, offset + normal_offset)
        )
    return StageHeightMap(
        vertices,
        faces,
        material_states=material_states,
        face_materials=face_materials,
        face_normals=face_normals,
        no_ceilings=no_ceilings,
    )


def load_stage_smd(path: str | Path) -> StageHeightMap:
    source = Path(path)
    return parse_stage_smd(
        source.read_bytes(), no_ceilings=_is_ll_stage(source)
    )


def stage_index(root: str | Path) -> dict[str, Path]:
    """Indexa ``*.smd`` do diretório ``Field`` por nome de mapa (sem caixa)."""
    directory = Path(root)
    index: dict[str, Path] = {}
    if not directory.is_dir():
        return index
    for path in sorted(directory.rglob("*.smd")):
        key = path.stem.casefold()
        # Prefere o mapa ativo fora de old/ quando houver duplicata.
        current = index.get(key)
        if current is None or (
            "old" in current.parts and "old" not in path.parts
        ):
            index[key] = path
    return index


__all__ = [
    "GRID_CELL",
    "LL_CEILING_NY",
    "SMD_FACE_SIZE_V72",
    "SMD_FACE_SIZE_V80",
    "SMD_HEADER_SIZE",
    "SMD_MATERIAL_GROUP_SIZE",
    "SMD_MATERIAL_MESH_STATE_OFFSET",
    "SMD_MATERIAL_SIZE",
    "SMD_STAGE_BLOCK_SIZE",
    "SMD_VERTEX_SIZE",
    "SMMAT_STAT_CHECK_FACE",
    "StageHeightMap",
    "load_stage_smd",
    "parse_stage_smd",
    "stage_index",
]
