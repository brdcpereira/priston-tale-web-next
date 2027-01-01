#!/usr/bin/env python3
"""NPC positions for the web "Mapa Guia" (web/guide.js).

    python3 -I export_npc.py <server>/GameServer npc.json <source>/field.cpp

Reads where the server places its NPCs (Field/*.spc), what each one does (NPC/*.npc) and its
Portuguese name (NPC/name/*.zhoon). Run it again after moving or adding NPCs.
Also writes quest.json next to it, for the quest card: { number: [ name, [map, x, z], ... ] } of the
NPCs with a number (*계급) the quests know, and 1 / 2 for Molly and Dfrain, who have none.
Output: { "map": [ [name, type, x, z], ... ] }, "map" being the name of the area's picture
(field.cpp SetName), which is not always the name of its stage and .spc files.
"""
import glob
import json
import os
import re
import struct
import sys

RECORD = 504        # one smTRNAS_PLAYERINFO in a .spc file

# first match wins; the keys are the server's NPC file keywords
TYPES = [
    ('equip', ('*무기판매', '*방어구판매')),
    ('shop', ('*잡화판매',)),
    ('storage', ('*아이템보관',)),
    ('craft', ('*아이템조합', '*아이템에이징', '*아이템연금', '*아이템제작', '*아이템제련', '*소켓', '*각인',
               '*룬스톤', '*아이템언락', '*믹스처리셋', '*크리스탈강화')),
    ('master', ('*스킬수련', '*직업전환')),
    ('quest', ('*퀘스트이벤트', '*퀘스트코드', '*윙퀘스트')),
    ('teleport', ('*텔레포트',)),
    ('clan', ('*클랜기능', '*블레스캐슬')),
    ('event', ('*이벤트', '*경품', '*별포인트', '*설문조사', '*보부상')),
]


def keywords(data):
    """{keyword: rest of the line} of an NPC file (a shop line without item codes is left out)."""
    out = {}
    for line in data.decode('cp949', 'replace').splitlines():
        if not line.startswith('*'):
            continue
        parts = line.split(None, 1)
        value = parts[1].strip() if len(parts) > 1 else ''
        if parts[0].endswith('판매') and not re.search(r'[A-Za-z]{2}\d{3}', value):
            continue
        out[parts[0]] = value
    return out


def kind(keys):
    if keys.get('*이벤트코드') == '121':
        return 'helper'
    for name, words in TYPES:
        if any(k.startswith(w) for k in keys for w in words):
            return name
    return 'other'


def quoted(data, key, encoding):
    m = re.search(rb'^\*' + key + rb'\s+"([^"\r\n]*)"', data, re.M)
    return m.group(1).decode(encoding, 'replace').strip() if m else ''


def picture_names(field_cpp):
    """{stage file name: map picture name} from the game's SetName( stage , picture ) lines."""
    out = {}
    for line in open(field_cpp, encoding='latin-1'):
        m = re.search(r'SetName\(\s*"([^"]+)"\s*,\s*"([^"]+)"', line.split('//')[0])
        if m:
            stage = m.group(1).replace('\\', '/').split('/')[-1].split('.')[0].lower()
            out[stage] = m.group(2).lower().replace('.tga', '')
    return out


def main(server, target, field_cpp):
    pictures = picture_names(field_cpp)
    npc_dir = os.path.join(server, 'NPC')
    files = {os.path.basename(f).lower(): f for f in glob.glob(os.path.join(npc_dir, '*')) if os.path.isfile(f)}
    names = {os.path.basename(f).lower(): f for f in glob.glob(os.path.join(npc_dir, 'name', '*'))}
    info = {}
    people = {}

    def describe(base):
        if base not in info:
            data = open(files[base], 'rb').read()
            linked = quoted(data, '연결파일'.encode('cp949'), 'cp949').replace('\\', '/').split('/')[-1].lower()
            name = quoted(open(names[linked], 'rb').read(), b'E_NAME', 'cp1252') if linked in names else ''
            name = name or quoted(data, b'Name', 'cp1252') or os.path.splitext(os.path.basename(files[base]))[0]
            info[base] = (name, kind(keywords(data)))
        return info[base]

    maps = {}
    missing = set()
    for spc in sorted(glob.glob(os.path.join(server, 'Field', '*.spc'))):
        data = open(spc, 'rb').read()
        found = []
        for at in range(0, len(data) - RECORD + 1, RECORD):
            rec = data[at:at + RECORD]
            if not struct.unpack_from('<i', rec, 4)[0]:
                continue
            base = rec[104:164].split(b'\0')[0].decode('cp949', 'replace').replace('\\', '/').split('/')[-1].lower()
            if base not in files:
                missing.add(base)
                continue
            x, _, z = struct.unpack_from('<iii', rec, RECORD - 28)
            name, what = describe(base)
            if what == 'other' and name.startswith('Guarda'):
                what = 'guard'
            entry = [name, what, x >> 8, z >> 8]
            if entry not in found:
                found.append(entry)
                m = re.search('^\\*계급'.encode('cp949') + rb'\s+(\d+)', open(files[base], 'rb').read(), re.M)
                code = int(m.group(1)) if m else {'Vovó Molly': 1, 'Ferreiro Dfrain': 2}.get(name, 0)
                stage = os.path.basename(spc).split('.')[0].lower()
                if (code in (1, 2, 2100) or 1001 <= code <= 1022) and not stage.startswith('o_'):		# the old copies of the maps
                    people.setdefault(code, [name]).append([pictures.get(stage, stage), x >> 8, z >> 8])
        if found:
            stage = os.path.basename(spc).split('.')[0].lower()
            maps[pictures.get(stage, stage)] = found

    with open(target, 'w', encoding='utf-8') as out:
        json.dump(maps, out, ensure_ascii=False, separators=(',', ':'))
    with open(os.path.join(os.path.dirname(os.path.abspath(target)), 'quest.json'), 'w', encoding='utf-8') as out:
        json.dump(people, out, ensure_ascii=False, separators=(',', ':'))
    kinds = {}
    for found in maps.values():
        for entry in found:
            kinds[entry[1]] = kinds.get(entry[1], 0) + 1
    print(len(maps), 'maps', sum(kinds.values()), 'NPCs', kinds)
    if missing:
        print('without NPC file:', sorted(missing))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3])
