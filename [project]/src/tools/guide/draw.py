#!/usr/bin/env python3
"""Ink-on-parchment drawing of a stage for the web "Mapa Guia", from its geometry.

    python3 -I draw.py <stage.smd> <name> <out dir>          (macOS: uses Chrome and sips)

Writes <out dir>/<name>.jpg and adds <name> to <out dir>/crop.json: which part of the game's
map rectangle the picture covers (it has a margin of mountains around the land, so the
fractions go a little past 0 and 1). draw.js does the drawing; rock cliffs are the
materials named stone-3*.
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'

PAD = 0.045       # empty paper around the land, as a part of its width
SHEETS = ('sea_', 'cloud', 'wa_0', 'irk036')      # textures of water, clouds and the void under Iron 2


def load(path):
    """(map rectangle L,T,R,B, materials, vertices, faces) of a .smd stage file."""
    b = open(path, 'rb').read()
    header = b[:24].split(b'\0')[0].decode('latin-1')
    assert header.startswith('SMD Stage data'), header
    v72 = header.endswith('0.72')
    i32 = lambda at: struct.unpack_from('<i', b, at)[0]
    u32 = lambda at: struct.unpack_from('<I', b, at)[0]
    materials, count_v, count_f = i32(28), i32(0x40260), i32(0x40264)
    rect = [v >> 8 for v in struct.unpack_from('<4i', b, 0x40290)]
    p = 556 + 262260
    mats = []
    if materials > 0:
        p += 88
        for _ in range(materials):
            q, used = p, u32(p)
            blend, state = i32(q + 29 * 4), i32(q + 41 * 4)
            p += 320
            name = ''
            if used:
                size = i32(p)
                p += 4
                names = b[p:p + size].split(b'\0')[0::2]
                p += size
                name = next((n.decode('cp949', 'replace') for n in names if n), '')
            name = name.replace('/', '\\').split('\\')[-1]
            seen = bool(used and name and not state & 0x400 and blend not in (3, 4, 5, 6))
            mats.append((name, seen))
    verts = [[round(c / 256, 1) for c in struct.unpack_from('<3i', b, p + i * 28 + 8)] for i in range(count_v)]
    p += count_v * 28
    faces = []
    for _ in range(count_f):
        if v72:
            f = [*struct.unpack_from('<4H', b, p + 8), struct.unpack_from('<h', b, p + 22)[0]]
            p += 28
        else:
            f = [*struct.unpack_from('<4i', b, p + 8), struct.unpack_from('<h', b, p + 30)[0]]
            p += 36
        if f[3] < len(mats) and max(f[:3]) < count_v:
            faces.append(f)
    return rect, mats, verts, faces


def backdrops(rect, mats, verts, faces):
    """Materials that are sea, clouds or a flat sheet under or around the stage: not land."""
    area, count, low, high = {}, {}, {}, {}
    for f in faces:
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = (verts[i] for i in f[:3])
        m = f[3]
        area[m] = area.get(m, 0) + abs((x1 - x0) * (z2 - z0) - (x2 - x0) * (z1 - z0)) / 2
        count[m] = count.get(m, 0) + 1
        low[m] = min(low.get(m, 1e9), y0, y1, y2)
        high[m] = max(high.get(m, -1e9), y0, y1, y2)
    box = (rect[2] - rect[0]) * (rect[3] - rect[1])
    return {m for m in area if mats[m][0].lower().startswith(SHEETS) or
            high[m] - low[m] < 40 and (area[m] > box * .3 or area[m] > box * .1 and area[m] / count[m] > box * .001)}


def shoot(script, data, width, height, target):
    """Run a drawing script of this folder in Chrome and save its canvas as a JPEG."""
    here = os.path.dirname(os.path.abspath(__file__))
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, 'data.js'), 'w') as f:
            f.write(data)
        with open(os.path.join(here, script)) as f, open(os.path.join(tmp, 'draw.js'), 'w') as t:
            t.write(f.read())
        with open(os.path.join(tmp, 'draw.html'), 'w') as f:
            f.write('<!doctype html><meta charset=utf-8><body style="margin:0;overflow:hidden">'
                    '<canvas id=c style="display:block;width:%dpx"></canvas>'
                    '<script src=data.js></script><script src=draw.js></script>' % width)
        shot = os.path.join(tmp, 'shot.png')
        subprocess.run([CHROME, '--headless=new', '--user-data-dir=' + os.path.join(tmp, 'profile'),
                        '--allow-file-access-from-files', '--force-device-scale-factor=2',
                        '--window-size=%d,%d' % (width, height), '--virtual-time-budget=30000',
                        '--screenshot=' + shot, 'file://' + os.path.join(tmp, 'draw.html')],
                       check=True, capture_output=True, timeout=300)
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
        subprocess.run(['sips', '-s', 'format', 'jpeg', '-s', 'formatOptions', '82', shot, '--out', target],
                       check=True, capture_output=True)


def main(stage, name, out):
    rect, mats, verts, faces = load(stage)
    left, top, right, bottom = rect
    sheets = backdrops(rect, mats, verts, faces)
    mats = [(n, seen and i not in sheets) for i, (n, seen) in enumerate(mats)]
    geo = {'pad': PAD, 'v': verts, 'f': faces, 'vis': [int(seen) for _, seen in mats],
           'rock': [int(n.lower().startswith('stone-3')) for n, _ in mats]}
    # the same frame draw.js picks: what can be seen from above, plus a margin
    pts = [verts[i] for f in faces if mats[f[3]][1] and f[4] <= 4096 for i in f[:3]]
    xs, zs = [p[0] for p in pts], [p[2] for p in pts]
    pad = (max(xs) - min(xs)) * PAD
    x0, x1, z0, z1 = min(xs) - pad, max(xs) + pad, min(zs) - pad, max(zs) + pad
    width = 1100                                     # CSS pixels; drawn at twice that
    height = round((z1 - z0) * 2200 / (x1 - x0) / 2)
    shoot('draw.js', 'window.GEO=' + json.dumps(geo, separators=(',', ':')) + ';', width, height,
          os.path.join(out, name + '.jpg'))
    crop_file = os.path.join(out, 'crop.json')
    crops = json.load(open(crop_file)) if os.path.exists(crop_file) else {}
    crops[name] = [round((x0 - left) / (right - left), 5), round((bottom - z1) / (bottom - top), 5),
                   round((x1 - left) / (right - left), 5), round((bottom - z0) / (bottom - top), 5), 'jpg']
    with open(crop_file, 'w') as f:
        json.dump(crops, f, separators=(',', ':'))
    print(name, crops[name])


if __name__ == '__main__':
    main(*sys.argv[1:4])
