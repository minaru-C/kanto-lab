"""Make usage.json from Smogon's usage statistics: which Pokemon and moves good players use, and with which others.

    python3 battle/make_usage.py                # downloads about 300 KB
    python3 battle/make_usage.py file:///...    # or uses the file you have

These are counts from the battles of one month in Gen 1 OU, the most played Gen 1 format on Pokemon Showdown. Better
players count more. The pkmn project, which also publishes them, says that they are in the public domain
(https://github.com/pkmn/smogon). Smogon's own sets, teams and texts are not, so none of those are used here.
"""
import json, pathlib, sys, urllib.request

HERE = pathlib.Path(__file__).parent
sys.path[:0] = [str(HERE.parent / 'pico')]
from random_teams import MOVE_NAMES, NAMES, showdown_id

SOURCE = 'https://www.smogon.com/stats/2026-11/chaos/gen1ou-1500.json'
LEAST = 0.01                                    # leave out what fewer than 1 in 100 do


def shares(counts, all, known):
    """{id: how many of them do this}, the most common first"""
    found = {showdown_id(name): round(n / all, 3) for name, n in counts.items() if showdown_id(name) in known and n / all >= LEAST}
    return dict(sorted(found.items(), key=lambda x: -x[1]))


def main(source=SOURCE):
    with urllib.request.urlopen(source) as f:
        data = json.load(f)['data']
    usage = {}
    for name, d in sorted(data.items(), key=lambda x: -x[1]['usage']):
        who, all = showdown_id(name), sum(d['Abilities'].values())      # everyone has one "ability": none
        if who in NAMES and all and d['usage'] >= 0.001:
            usage[who] = dict(usage=round(d['usage'], 4), moves=shares(d['Moves'], all, MOVE_NAMES),
                              mates=shares(d['Teammates'], all, NAMES))
    lines = ',\n'.join('%s: %s' % (json.dumps(who), json.dumps(d)) for who, d in usage.items())
    (HERE / 'usage.json').write_text('{\n%s\n}\n' % lines, encoding='utf-8')
    print('%d Pokemon' % len(usage))


if __name__ == '__main__':
    main(*sys.argv[1:])
