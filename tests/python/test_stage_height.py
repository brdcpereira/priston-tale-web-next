from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.stage_height import (  # noqa: E402
    SMD_HEADER_SIZE,
    SMD_STAGE_BLOCK_SIZE,
    load_stage_smd,
    parse_stage_smd,
    stage_index,
)

FIELD_DIR = ROOT / "[project]" / "dist" / "server" / "Field"
REAL_SMD = FIELD_DIR / "forest" / "fore-1.smd"


def build_stage(
    vertices,
    faces,
    *,
    version=72,
    material_count=1,
    material_in_use=True,
    material_states=(1,),
    texture_name=b"field\\test\\tile.bmp\x00",
):
    header = bytearray(SMD_HEADER_SIZE)
    magic = (
        b"SMD Stage data Ver 0.72"
        if version == 72
        else b"SMD Stage data Ver 0.80"
    )
    header[0 : len(magic)] = magic
    struct.pack_into("<i", header, 28, material_count)
    block = bytearray(SMD_STAGE_BLOCK_SIZE)
    struct.pack_into(
        "<4i", block, 262196, len(vertices), len(faces), 0, 0
    )
    material_group = bytearray(88)
    struct.pack_into("<i", material_group, 8, material_count)
    materials = bytearray()
    for index in range(material_count):
        record = bytearray(320)
        struct.pack_into("<I", record, 0, 1 if material_in_use else 0)
        state = (
            material_states[index]
            if index < len(material_states)
            else 1
        )
        struct.pack_into("<I", record, 168, state)
        materials.extend(record)
        if material_in_use:
            materials.extend(struct.pack("<i", len(texture_name)))
            materials.extend(texture_name)
    vertex_data = bytearray()
    for x, y, z in vertices:
        record = bytearray(28)
        struct.pack_into("<3i", record, 8, x, y, z)
        vertex_data.extend(record)
    face_data = bytearray()
    for face in faces:
        a, b, c, material = face[:4]
        normal_y = face[4] if len(face) > 4 else 0
        if version == 72:
            record = bytearray(28)
            struct.pack_into("<4H", record, 8, a, b, c, material)
            struct.pack_into("<4h", record, 20, 0, normal_y, 0, 0)
        else:
            record = bytearray(36)
            struct.pack_into("<4I", record, 8, a, b, c, material)
            struct.pack_into("<4h", record, 28, 0, normal_y, 0, 0)
        face_data.extend(record)
    return bytes(header + block + material_group + materials + vertex_data + face_data)


class StageHeightTests(unittest.TestCase):
    def test_height_interpolates_triangle_and_falls_back_to_nearest_vertex(self):
        vertices = [
            (0, 100, 0),
            (1000, 200, 0),
            (0, 300, 1000),
        ]
        data = build_stage(vertices, [(0, 1, 2, 0)])
        stage = parse_stage_smd(data)
        self.assertEqual(stage.height_at(0, 0), 100)
        self.assertEqual(stage.height_at(500, 0), 150)
        self.assertEqual(stage.height_at(0, 500), 200)
        self.assertEqual(stage.height_at(250, 250), 175)
        # Fora dos triângulos: usa o vértice mais próximo (fallback).
        self.assertEqual(stage.height_at(0, 9000), 300)

    def test_reads_v80_faces_and_skips_unused_materials(self):
        vertices = [(0, 0, 0), (10, 300, 0), (0, 0, 10)]
        data = build_stage(
            vertices,
            [(0, 1, 2, 0)],
            version=80,
            material_count=2,
            material_in_use=False,
        )
        stage = parse_stage_smd(data)
        self.assertEqual(stage.height_at(5, 0), 150)

    def test_rejects_bad_header_and_truncated_data(self):
        with self.assertRaises(ValueError):
            parse_stage_smd(b"not a stage")
        with self.assertRaises(ValueError):
            parse_stage_smd(b"SMD Stage data Ver 0.72")
        data = build_stage([(0, 0, 0), (1, 0, 0), (0, 0, 1)], [(0, 1, 2, 0)])
        with self.assertRaises(ValueError):
            parse_stage_smd(data[:-28])

    def test_mesh_state_filters_non_floor_faces(self):
        vertices = [
            (0, 100, 0),
            (1000, 100, 0),
            (0, 100, 1000),
            (0, 900, 0),
            (1000, 900, 0),
            (0, 900, 1000),
        ]
        faces = [
            (0, 1, 2, 0),  # material 0: floor with CHECK_FACE
            (3, 4, 5, 1),  # material 1: higher face without CHECK_FACE
        ]
        data = build_stage(
            vertices,
            faces,
            material_count=2,
            material_states=(1, 0),
        )
        stage = parse_stage_smd(data)
        self.assertEqual(stage.height_at(250, 250), 100)
        data_v80 = build_stage(
            vertices,
            faces,
            version=80,
            material_count=2,
            material_states=(1, 0),
        )
        stage_v80 = parse_stage_smd(data_v80)
        self.assertEqual(stage_v80.height_at(250, 250), 100)
        self.assertEqual(stage_v80.face_materials, (0, 1))

    def test_ll_ceilings_are_skipped_only_for_ll_maps(self):
        vertices = [
            (0, 100, 0),
            (1000, 100, 0),
            (0, 100, 1000),
            (0, 900, 0),
            (1000, 900, 0),
            (0, 900, 1000),
        ]
        faces = [
            (0, 1, 2, 0, 0),  # floor
            (3, 4, 5, 0, 5000),  # ceiling normal y > LL_CEILING_NY
        ]
        data = build_stage(vertices, faces)
        old_style = parse_stage_smd(data)
        self.assertEqual(old_style.height_at(250, 250), 900)
        ll_style = parse_stage_smd(data, no_ceilings=True)
        self.assertEqual(ll_style.height_at(250, 250), 100)
        self.assertEqual(ll_style.face_normals[1][1], 5000)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ll_path = root / "LL" / "LLCave1.smd"
            ll_path.parent.mkdir()
            ll_path.write_bytes(data)
            self.assertEqual(
                load_stage_smd(ll_path).height_at(250, 250), 100
            )
            normal_path = root / "forest" / "fore-1.smd"
            normal_path.parent.mkdir()
            normal_path.write_bytes(data)
            self.assertEqual(
                load_stage_smd(normal_path).height_at(250, 250), 900
            )

    def test_stage_index_prefers_active_map_over_old(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "old").mkdir()
            old = root / "old" / "o_fore-1.smd"
            active = root / "forest" / "fore-1.smd"
            active.parent.mkdir()
            old.write_bytes(b"x")
            active.write_bytes(b"y")
            index = stage_index(root)
            self.assertEqual(index["o_fore-1"], old)
            self.assertEqual(index["fore-1"], active)

    @unittest.skipUnless(REAL_SMD.exists(), "fore-1.smd ausente")
    def test_real_fore1_stage_height(self):
        stage = load_stage_smd(REAL_SMD)
        # Primeiro ponto ativo de fore-1.ase.spp: (3283, -13037) * 256.
        self.assertEqual(
            stage.height_at(3283 * 256, -13037 * 256), 78875
        )


if __name__ == "__main__":
    unittest.main()
