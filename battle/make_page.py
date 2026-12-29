"""Make pico/page.gz, the page that the Pico serves by itself: kanto_lab_UI.html, on_pico.js, and what they need to know.

Run it after a change in one of these, then copy page.gz to the Pico. native/box.wasm is made by native/build.py.
"""
import base64, gzip, json, sys

import lab
import legal
import opponents
import team_store
import trading
from gen1_duel import NOT_FOR_US, POKEDEX, TYPES

PAGE = lab.PROJ / 'pico/page.gz'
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
    return gzip.compress((before + '<script>\n' + script() + '</script>\n' + start + after).encode(), 9, mtime=0)


if __name__ == '__main__':
    PAGE.write_bytes(page())
    print('%s: %d bytes' % (PAGE.name, PAGE.stat().st_size))
