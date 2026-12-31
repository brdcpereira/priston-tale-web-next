#!/usr/bin/env python3
"""Data for the web "Mapa do Mundo" (web/guide.js) and for its drawing (draw_world.py).

    python3 -I export_world.py <server>/GameServer <site>/data-muted/Field <source>/field.cpp <out dir>

Writes world.json (areas, dungeons, monsters, bosses) and land.json (the land each outdoor
stage covers, for the drawing). Run it again after changing spawns, monsters or areas.
The game's outdoor stages share one coordinate system, so the world draws itself; PLACED
moves the few that sit far away from the continent.
"""
import glob
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from draw import load  # noqa: E402

UNIT = 64       # game units per cell of land.json
# picture name -> where its middle goes on the drawing (x, z); only for areas off the continent
PLACED = {'landofnurwn': (80000, 38000), 'oblivion': (82000, 4000)}
CONTINENT = {'fore-1', 'fore-2', 'fore-3', 'village-2', 'ruin-1', 'ruin-2', 'ruin-3', 'ruin-4', 'de-1', 'de-2', 'de-3',
             'de-4', 'village-1', 'forever-fall-01', 'forever-fall-02', 'forever-fall-03', 'forever-fall-04', 'pilai',
             'iron-1', 'iron-2', 'ice_ura', 'ice1', 'ice2', 'greedy', 'lost', 'losttemple', 'castle'}


def fields(path):
    """{number: {stage, pic, center, gates, warps}} from the InitField code of field.cpp."""
    src = open(path, encoding='latin-1').read()
    src = re.sub(r'/\*.*?\*/', '', src[src.index('FieldCode = cnt;'):], flags=re.S)
    out, cnt = {0: {'gates': [], 'warps': []}}, 0

    def ref(s):         # "cnt+2" or "24"
        m = re.fullmatch(r'(cnt)?\s*([+-]?\s*\d+)?', s.strip())
        return (cnt if m.group(1) else 0) + int((m.group(2) or '0').replace(' ', ''))

    for raw in src.splitlines():
        line = raw.split('//')[0]
        if re.search(r'\bcnt\s*\+\+', line):
            cnt += 1
        out.setdefault(cnt, {'gates': [], 'warps': []})
        m = re.search(r'sField\[\s*cnt\s*\]\.(\w+)\(\s*(.*?)\s*\)\s*;', line)
        if not m:
            continue
        f, a, area = m.group(1), m.group(2), out[cnt]
        nums = re.findall(r'(?<![\w+])-?\d+', a.split(']')[-1])
        if f == 'SetName' and a.count('"') == 4:
            stage, pic = re.findall(r'"([^"]+)"', a)
            area['stage'] = stage.replace('\\\\', '/').lower().replace('.ase', '')
            area['pic'] = pic.lower().replace('.tga', '')
        elif f == 'SetCenterPos' and len(nums) == 2:
            area['center'] = [int(v) for v in nums]
        elif f == 'AddGate' and len(nums) >= 2:
            area['gates'].append([ref(re.search(r'\[(.*?)\]', a).group(1)), int(nums[0]), int(nums[1])])
        elif f == 'AddWarpGate' and len(nums) >= 2:
            area['warps'].append([int(nums[0]), int(nums[1])])
        elif f == 'AddWarpOutGate' and area['warps']:
            area['warps'][-1] += [ref(re.search(r'\[(.*?)\]', a).group(1))] + [int(v) for v in nums[:2]]
    return {k: v for k, v in out.items() if 'stage' in v and not v['pic'].startswith('o_')}


def value(data, key):
    m = re.search(r'^\*' + key + r'[ \t]+"?([^"\r\n]*)', data, re.M)
    return m.group(1).strip() if m else ''


def monsters(server):
    """{game name: (Portuguese name, level)} of every monster file."""
    names = {os.path.basename(f).lower(): f for f in glob.glob(os.path.join(server, 'Monster', 'name', '*'))}
    out = {}
    for path in sorted(glob.glob(os.path.join(server, 'Monster', '*.inf'))):
        data = open(path, encoding='cp949', errors='replace').read()
        linked = value(data, '연결파일').replace('\\', '/').split('/')[-1].lower()
        name = ''
        if linked in names:
            name = value(open(names[linked], encoding='cp1252', errors='replace').read(), 'E_NAME')
        # no linked file: the server takes the name from the monster file itself
        name = name or value(open(path, encoding='cp1252', errors='replace').read(), 'E_NAME')
        level = re.match(r'\d+', value(data, '레벨'))
        out[value(data, '이름')] = (name or value(data, 'Name'), int(level.group()) if level else 0)
    return out


def spawns(path, known):
    """([[monster, level], ...], [[boss, level, [hours, server time]], ...]) of a .spm file."""
    common, bosses = {}, {}
    for line in open(path, encoding='cp949', errors='replace'):
        m = re.match(r'\*출연자두목\s+"([^"]*)"\s+"[^"]*"\s+\d+\s+([\d \t]+)', line)
        if m and m.group(1).strip() in known:
            name, level = known[m.group(1).strip()]
            hours = sorted({int(h) % 24 for h in m.group(2).split()} | set(bosses.get(name, (0, []))[1]))
            bosses[name] = (level, hours)
            continue
        m = re.match(r'\*출연자\s+"([^"]*)"\s+(\d+)', line)
        if m and int(m.group(2)) and m.group(1).strip() in known:
            name, level = known[m.group(1).strip()]
            common[name] = level
    return (sorted(([n, l] for n, l in common.items() if n), key=lambda v: v[1]),
            sorted(([n, l, h] for n, (l, h) in bosses.items() if n), key=lambda v: v[1]))


def has_points(path):
    """Whether a .spp file has any place in use (12 bytes each: state, x, z); no place, no monsters."""
    data = open(path, 'rb').read()
    return any(struct.unpack_from('<i', data, i)[0] for i in range(0, len(data) - 11, 12))


def footprint(stage):
    """(map rectangle, [first cell x, first cell z], rows of [start, length, ...]) of a stage."""
    rect, mats, verts, faces = load(stage)
    cells = set()
    for f in faces:
        if not mats[f[3]][1] or f[4] > 4096:
            continue
        (x0, _, y0), (x1, _, y1), (x2, _, y2) = ([c / UNIT for c in verts[i]] for i in f[:3])
        d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(d) < 1e-6:
            continue
        for y in range(int(min(y0, y1, y2)) - 1, int(max(y0, y1, y2)) + 2):
            for x in range(int(min(x0, x1, x2)) - 1, int(max(x0, x1, x2)) + 2):
                w0 = ((y1 - y2) * (x + .5 - x2) + (x2 - x1) * (y + .5 - y2)) / d
                w1 = ((y2 - y0) * (x + .5 - x2) + (x0 - x2) * (y + .5 - y2)) / d
                if w0 >= 0 and w1 >= 0 and w0 + w1 <= 1:
                    cells.add((x, y))
    xs, ys = [c[0] for c in cells], [c[1] for c in cells]
    rows = []
    for y in range(min(ys), max(ys) + 1):
        runs, start = [], None
        for x in range(min(xs), max(xs) + 2):
            on = (x, y) in cells
            if on and start is None:
                start = x
            elif not on and start is not None:
                runs += [start, x - start]
                start = None
        rows.append(runs)
    return rect, [min(xs), min(ys), max(xs), max(ys)], rows


def main(server, stages, field_cpp, out):
    table, known = fields(field_cpp), monsters(server)
    spm = {os.path.basename(f).lower(): f for f in glob.glob(os.path.join(server, 'Field', '*'))}
    smd = {os.path.relpath(f, stages).lower()[:-4]: f for f in glob.glob(stages + '/**/*.smd', recursive=True)}
    areas, land, entries = {}, {}, {}
    for f in table.values():
        key = f['pic']
        path, points = (spm.get(f['stage'].split('/')[-1] + '.ase' + ext) for ext in ('.spm', '.spp'))
        common, bosses = spawns(path, known) if path and points and has_points(points) else ([], [])
        area = {'m': common, 'b': bosses}
        if key in CONTINENT or key in PLACED:
            rect, box, rows = footprint(smd[f['stage']])
            area['r'] = rect
            middle = [(rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2]
            if key in PLACED:
                area['o'] = [PLACED[key][0] - middle[0], PLACED[key][1] - middle[1]]
            area['c'] = middle
            land[key] = {'box': box, 'rows': rows, 'o': area.get('o', [0, 0])}
        areas[key] = area
    # dungeons: at the first outdoor warp that leads to them, then through one another
    grown = True
    while grown:
        grown = False
        for f in table.values():
            for w in f['warps']:
                to = table.get(w[2], {}).get('pic') if len(w) > 2 else None
                if not to or 'r' in areas[to] or to in entries:
                    continue
                if 'r' in areas[f['pic']]:
                    entries[to] = w[:2]
                elif f['pic'] in entries:
                    entries[to] = entries[f['pic']]
                else:
                    continue
                areas[to]['e'], grown = entries[to], True
    # or where the way out of one leads
    for f in table.values():
        for w in f['warps']:
            if len(w) == 5 and 'r' in areas.get(table.get(w[2], {}).get('pic'), {}) and 'r' not in areas[f['pic']]:
                areas[f['pic']].setdefault('e', w[3:])
    gates = [[f['pic'], table[g[0]]['pic'], g[1], g[2]] for f in table.values() for g in f['gates']
             if g[0] in table and 'r' in areas[f['pic']] and 'r' in areas[table[g[0]]['pic']]]
    # keep what the map can show: places on it, or with something to look for
    areas = {k: v for k, v in areas.items() if 'r' in v or 'e' in v or v['m'] or v['b']}
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'world.json'), 'w', encoding='utf-8') as fp:
        json.dump({'areas': areas}, fp, ensure_ascii=False, separators=(',', ':'))
    with open(os.path.join(out, 'land.json'), 'w') as fp:
        json.dump({'unit': UNIT, 'land': land, 'gates': gates}, fp, separators=(',', ':'))
    for k, v in areas.items():
        print(k, 'on map' if 'r' in v else v.get('e', 'no entrance'), len(v['m']), 'monsters',
              '%d-%d' % (v['m'][0][1], v['m'][-1][1]) if v['m'] else '', [b[0] for b in v['b']])


if __name__ == '__main__':
    main(*sys.argv[1:5])
