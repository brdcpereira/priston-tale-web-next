#!/usr/bin/env python3
"""Ways out of every area for the web "Mapa Guia" (web/guide.js).

    python3 -I export_exits.py <site>/data-muted/Field <source>/field.cpp exits.json

The gates of field.cpp only tell the game when to load the next area: they stand near the
passage, not in it, and some are leftovers of another area. Here an exit is where the ground of
the two stages really meets, and its arrow points from one ground to the other.
Output: { "map": [ [neighbour, x, z, angle], [neighbour, x, z], ... ] }: angle in degrees on the
picture (0 right, 90 down); a portal has none. Run it again after changing areas.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from draw import load  # noqa: E402
from export_world import fields  # noqa: E402

UNIT = 32           # game units per cell
STEP = 40           # the most two grounds differ in height where one walks across
LEVEL = 4           # and where they are one ground
NEAR = 2500         # a passage this far from the gate is another one
AROUND = 20         # cells around the passage that tell its direction


def ground(stage):
    """{cell: height} of what one can stand on."""
    _, mats, verts, faces = load(stage)
    out = {}
    for f in faces:
        if not mats[f[3]][1] or f[4] > 4096:        # unseen, or a ceiling
            continue
        p0, p1, p2 = (verts[i] for i in f[:3])
        (x0, h0, y0), (x1, h1, y1), (x2, h2, y2) = p0, p1, p2
        d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        a, b, c = math.dist(p0, p1), math.dist(p1, p2), math.dist(p2, p0)
        s = (a + b + c) / 2
        full = 2 * math.sqrt(max(0, s * (s - a) * (s - b) * (s - c)))
        if abs(d) < 1e-6 or abs(d) < full * .7:     # a wall
            continue
        for y in range(math.floor(min(y0, y1, y2) / UNIT), math.ceil(max(y0, y1, y2) / UNIT) + 1):
            for x in range(math.floor(min(x0, x1, x2) / UNIT), math.ceil(max(x0, x1, x2) / UNIT) + 1):
                u = ((y1 - y2) * (x * UNIT - x2) + (x2 - x1) * (y * UNIT - y2)) / d
                v = ((y2 - y0) * (x * UNIT - x2) + (x0 - x2) * (y * UNIT - y2)) / d
                if u > -.01 and v > -.01 and u + v < 1.01:
                    out[x, y] = max(out.get((x, y), -1e9), u * h0 + v * h1 + (1 - u - v) * h2)
    return out


def walkable(out):
    """The largest piece of ground one can walk over: not the tops of the cliffs around it."""
    best, left = [], set(out)
    while left:
        todo, piece = [left.pop()], []
        while todo:
            x, y = c = todo.pop()
            piece.append(c)
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n in left and abs(out[n] - out[c]) < STEP:
                    left.remove(n)
                    todo.append(n)
        best = max(best, piece, key=len)
    return {c: out[c] for c in best}


def gap(a, b, c):
    """The difference in height between cell c of a and the ground of b next to it."""
    return min(abs(b.get((c[0] + dx, c[1] + dy), 1e9) - a[c]) for dx in (-1, 0, 1) for dy in (-1, 0, 1))


def passages(a, b):
    """Groups of cells of a that touch the ground of b."""
    touch = {c for c in a if gap(a, b, c) < STEP}
    out = []
    while touch:
        todo, group = [touch.pop()], []
        while todo:
            c = todo.pop()
            group.append(c)
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    n = c[0] + dx, c[1] + dy
                    if n in touch:
                        touch.remove(n)
                        todo.append(n)
        out.append(group)
    return out


def middle(cells):
    return sum(c[0] for c in cells) / len(cells), sum(c[1] for c in cells) / len(cells)


def main(folder, field_cpp, target):
    files = {}
    for root, _, names in os.walk(folder):
        for n in names:
            files[os.path.relpath(os.path.join(root, n), folder).replace(os.sep, '/').lower()] = os.path.join(root, n)
    areas = fields(field_cpp)
    grounds, out = {}, {}

    def land(n):
        if n not in grounds:
            whole = ground(files[areas[n]['stage'] + '.smd'])
            grounds[n] = walkable(whole), whole
        return grounds[n]

    for n, area in areas.items():
        for to, x, z in area['gates']:
            if to not in areas:
                continue
            for a, b in zip(land(n), land(to)):     # a seam can cut the way in two: then any ground
                found = [(round(math.dist(middle(g), (x / UNIT, z / UNIT)) * UNIT), g) for g in passages(a, b) if len(g) > 2]
                # where the two are one ground first (a bridge), not where they just pass close (the ditch under it)
                found.sort(key=lambda g: (g[0] >= NEAR, sum(gap(a, b, c) < LEVEL for c in g[1]) * 2 < len(g[1]), g[0]))
                if found and found[0][0] < NEAR:
                    break
            print(area['pic'], '->', areas[to]['pic'], (x, z),
                  [(d, len(g), [round(v * UNIT) for v in middle(g)]) for d, g in found[:4]])
            if not found or found[0][0] > NEAR:
                continue
            mx, mz = middle(found[0][1])
            if any(e[0] == areas[to]['pic'] and math.dist(e[1:3], (mx * UNIT, mz * UNIT)) < 300 for e in out.get(area['pic'], [])):
                continue                            # the same passage, listed by both areas
            near = [middle([c for c in g if math.dist(c, (mx, mz)) < AROUND]) for g in (a, b)]
            dx, dz = near[1][0] - near[0][0], near[1][1] - near[0][1]
            angle = round(math.degrees(math.atan2(-dz, dx)) / 45) * 45
            # the middle of a bent passage may be a cliff: the ground nearest to it, one walks there
            here = [v * UNIT for v in min(found[0][1], key=lambda c: math.dist(c, (mx, mz)))]
            out.setdefault(area['pic'], []).append([areas[to]['pic'], *here, angle])
            out.setdefault(areas[to]['pic'], []).append([area['pic'], *here, (angle + 360) % 360 - 180])
        for warp in area['warps']:
            if len(warp) > 2 and warp[2] in areas and warp[2] != n:
                out.setdefault(area['pic'], []).append([areas[warp[2]]['pic'], *warp[:2]])
    with open(target, 'w') as f:
        json.dump(out, f, separators=(',', ':'))
    print(len(out), 'areas', sum(len(v) for v in out.values()), 'exits')


if __name__ == '__main__':
    main(*sys.argv[1:4])
