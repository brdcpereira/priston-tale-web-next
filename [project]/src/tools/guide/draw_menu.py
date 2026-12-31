#!/usr/bin/env python3
"""The X menu's planks for the web page, made from the game's own ExitMenu art.

    python3 -I draw_menu.py <data>/image/Sinimage/Inter <out dir>      (macOS: uses Chrome)

Writes <out dir>/menu.png: on the left the menu at rest, on the right the lit planks that
show under the mouse, both at the game's own pixel size (the page scales them like the game
scales its interface). The originals only say "Help" and "Quit": the wood between the bolts
is filled in, the planks are widened and the labels are written again.
"""
import base64
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import zlib

CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
LABELS = ['Atualizar Jogo', 'Personagens', 'Configurações', 'Ajuda', 'Sair']
WIDTH, PITCH, TAIL = 118, 31, 5       # plank width, plank to plank, chains under the last one
LEFT, RIGHT = 26, 74                  # the original's letters are between these columns


def read(path):
    """Rows of (r, g, b, a) of a .tga/.bmp of the game (their headers are scrambled)."""
    b = bytearray(open(path, 'rb').read())
    bmp = b[:2] == b'A8'
    assert bmp or b[:2] == b'G8', path
    b[:2] = b'BM' if bmp else b'\0\0'
    for i in range(2, 14 if bmp else 18):
        b[i] = (b[i] - i * i) & 255
    if bmp:
        at, (w, h), bits = struct.unpack_from('<I', b, 10)[0], struct.unpack_from('<ii', b, 18), struct.unpack_from('<H', b, 28)[0]
    else:
        at, (w, h), bits = 18 + b[0], struct.unpack_from('<HH', b, 12), b[16]
    n = bits // 8
    line = (w * n + 3) & ~3 if bmp else w * n
    rows = []
    for y in range(h):
        s = at + (h - 1 - y) * line
        rows.append([(b[p + 2], b[p + 1], b[p], b[p + 3] if n == 4 else 255) for p in range(s, s + w * n, n)])
    return rows


def widen(row, width):
    """The row without its letters, `width` wide: the clean wood of both ends, blended."""
    size = len(row)
    tail = size - RIGHT
    middle = width - LEFT - tail
    a, b = row[LEFT - 11:LEFT], row[RIGHT:RIGHT + 11]
    fold = lambda part, i: part[abs((i + 10) % 20 - 10)]
    out = row[:LEFT]
    for i in range(middle):
        t = i / (middle - 1)
        out.append(tuple(round(p * (1 - t) + q * t) for p, q in zip(fold(a[::-1], i), fold(b, middle - 1 - i))))
    return out + row[RIGHT:]


def compose(folder):
    menu = [r[:98] for r in read(os.path.join(folder, 'ExitMenu.tga'))]
    lit_top, lit = read(os.path.join(folder, 'Option.bmp')), read(os.path.join(folder, 'Exit.bmp'))
    first, other = [widen(r, WIDTH) for r in menu[:PITCH]], [widen(r, WIDTH) for r in menu[PITCH:PITCH * 2]]
    # the second plank's own gap is cut short in the art: the first one's is the same
    other = other[:21] + first[21:]
    rest = first + other * (len(LABELS) - 1)
    rest = rest[:PITCH * len(LABELS) - 10 + TAIL]
    on = [list(r) for r in rest]
    for i in range(len(LABELS)):
        for y, r in enumerate(lit_top if i == 0 else lit):
            on[i * PITCH + 1 + y][1:WIDTH - 1] = widen(r, WIDTH - 2)
    return [a + b for a, b in zip(rest, on)]


def png(rows):
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    raw = b''.join(b'\0' + bytes(c for p in r for c in p) for r in rows)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', len(rows[0]), len(rows), 8, 6, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


PAGE = '''<!doctype html><meta charset=utf-8><body><script>
var im = new Image(); im.onload = function () {
	var c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
	var g = c.getContext('2d'); g.drawImage(im, 0, 0);
	g.font = 'bold 11px Superclarendon'; g.textAlign = 'center'; g.textBaseline = 'alphabetic';
	%s.forEach(function (t, i) {
		var y = i * %d + 14.5, w = %d;
		g.fillStyle = '#1c0d06';
		[[-1, 0], [1, 0], [0, -1], [0, 1], [1, 1]].forEach(function (d) { g.fillText(t, w / 2 + d[0], y + d[1]); });
		g.fillStyle = '#ffc400'; g.fillText(t, w / 2, y);
		g.fillStyle = '#fff4cf'; g.fillText(t, w * 1.5 + 1, y + 1);
		g.fillStyle = '#100a05'; g.fillText(t, w * 1.5, y);
	});
	document.body.textContent = 'PNG:' + c.toDataURL('image/png').split(',')[1] + ':END';
}; im.src = 'data:image/png;base64,%s';</script>'''


def main(folder, out):
    page = PAGE % (json.dumps(LABELS), PITCH, WIDTH, base64.b64encode(png(compose(folder))).decode())
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, 'menu.html'), 'w', encoding='utf-8') as f:
            f.write(page)
        dom = subprocess.run([CHROME, '--headless=new', '--user-data-dir=' + os.path.join(tmp, 'profile'), '--virtual-time-budget=3000',
                              '--dump-dom', 'file://' + os.path.join(tmp, 'menu.html')], check=True, capture_output=True, timeout=60).stdout.decode()
    with open(os.path.join(out, 'menu.png'), 'wb') as f:
        f.write(base64.b64decode(re.search('PNG:(.*?):END', dom).group(1)))


if __name__ == '__main__':
    main(*sys.argv[1:3])
