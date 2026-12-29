"""Make pico/page.gz, the page that the Pico serves by itself: kanto_lab_UI.html, on_pico.js, and what they need to know.

Run it after a change in one of these, then copy page.gz to the Pico. native/box.wasm is made by native/build.py. It also
makes pico/icon.png, for the home screen of a phone.
"""
import base64, gzip, json, struct, sys, zlib

import lab
import legal
import opponents
import team_store
import trading
from gen1_duel import NOT_FOR_US, POKEDEX, TYPES

PAGE, ICON = lab.PROJ / 'pico/page.gz', lab.PROJ / 'pico/icon.png'
STATS = 'HP', 'Attack', 'Defense', 'Speed', 'Special'


def data():
    number = {name: m['id'] for name, m in lab.MOVES.items()}
    return dict(
        base={name: [lab.IDS[name], a, b, rate, team_store.GROWTH.index(growth), *(stats[k] for k in STATS)]
              for name, (rate, a, b, growth, stats) in lab.TYPED.items()},
        moves=[[name, m['max_pp']] for name, m in sorted(lab.MOVES.items(), key=lambda x: x[1]['id'])],
        legal={name: [d['from'], d['at'], [[level, [number[m] for m in known]] for level, known in d['starts']],
                      [[level, number[m]] for level, m in d['levels']], [number[m] for m in d['machines']]] for name, d in legal.DATA.items()},
        letters=lab.BYTES, notForUs=NOT_FOR_US, pokedex=POKEDEX.hex(), types=TYPES, vitamins=opponents.VITAMINS,
        trainers=opponents.TRAINERS, gauntlet=opponents.GAUNTLET, four=opponents.ELITE_FOUR, skills=opponents.SKILLS, stats=opponents.STATS,
        training=trading.TRAINING, dvs=trading.DVS, first=trading.FIRST, own=dict(name=lab.NAME, team=lab.TEAM))


def script():
    wasm = base64.b64encode((lab.HERE / 'native/box.wasm').read_bytes()).decode()
    return 'const DATA = %s;\nconst WASM = "%s";\n%s' % (json.dumps(data(), ensure_ascii=False, separators=(',', ':')), wasm,
                                                         (lab.HERE / 'on_pico.js').read_text(encoding='utf-8'))


def page():
    html = (lab.PROJ / 'kanto_lab_UI.html').read_text(encoding='utf-8')
    before, start, after = html.partition("<script>\n'use strict';\n")
    assert start and '</script' not in script()
    before = before.replace('<link rel="icon"', '<link rel="apple-touch-icon" href="/icon.png">\n<link rel="icon"')
    return gzip.compress((before + '<script>\n' + script() + '</script>\n' + start + after).encode(), 9, mtime=0)


def icon(size=192):
    """The small picture in the page's <link rel="icon">, without round corners: phones cut those themselves."""
    case, screen, button = (0x55, 0x56, 0x6b), (0xc9, 0xd3, 0xa4), (0xc2, 0x36, 0x7c)
    colors = [screen] + [tuple(round(a + (b - a) * i / 14) for a, b in zip(case, button)) for i in range(15)]     # 1 to 15: more and more button
    def color(x, y):
        if 3 <= x < 13 and 3 <= y < 11: return 0
        edge = (1.3 - ((x - 11) ** 2 + (y - 13.2) ** 2) ** 0.5) * size / 16 + 0.5     # in pixels, for a smooth one
        return 1 + round(14 * min(1, max(0, edge)))
    rows = [[color((x + 0.5) * 16 / size, (y + 0.5) * 16 / size) for x in range(size)] for y in range(size)]
    lines = b''.join(b'\0' + bytes(row[i] << 4 | row[i + 1] for i in range(0, size, 2)) for row in rows)
    chunk = lambda kind, data: struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 4, 3, 0, 0, 0))
            + chunk(b'PLTE', bytes(sum(colors, ()))) + chunk(b'IDAT', zlib.compress(lines, 9)) + chunk(b'IEND', b''))


if __name__ == '__main__':
    for file, made in (PAGE, page()), (ICON, icon()):
        file.write_bytes(made)
        print('%s: %d bytes' % (file.name, len(made)))
