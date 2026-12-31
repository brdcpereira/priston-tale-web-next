#!/usr/bin/env python3
"""The painted world map for the web "Mapa do Mundo".

    python3 -I draw_world.py <land.json> <world.json> <out dir>     (macOS: uses Chrome and sips)

Both files come from export_world.py. Writes world.jpg, and world.json with the part of the
world the picture shows ("view": x0, z0, x1, z1 in game units).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from draw import shoot  # noqa: E402

VIEW = [-32000, -40000, 99000, 85000]
WIDTH = 2700


def main(land, world, out):
    height = round((VIEW[3] - VIEW[1]) * WIDTH / (VIEW[2] - VIEW[0]))
    data = 'window.VIEW=%s;window.PXW=%d;window.LAND=%s;' % (json.dumps(VIEW), WIDTH, open(land).read())
    shoot('draw_world.js', data, WIDTH // 2, height // 2, os.path.join(out, 'world.jpg'))
    info = json.load(open(world, encoding='utf-8'))
    info['view'] = VIEW
    with open(os.path.join(out, 'world.json'), 'w', encoding='utf-8') as f:
        json.dump(info, f, ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main(*sys.argv[1:4])
