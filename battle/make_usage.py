"""Make usage.json from Smogon's usage statistics: which Pokemon and moves good players use, and with which others.

    python3 battle/make_usage.py                # the newest month, about 300 KB to download
    python3 battle/make_usage.py 2026-11        # or this one
    python3 battle/make_usage.py file:///...    # or the file you have

These are counts from the battles of one month in Gen 1 OU, the most played Gen 1 format on Pokemon Showdown. Better
players count more. A new month appears around the first day of the next one. The pkmn project, which also publishes
them, says that they are in the public domain (https://github.com/pkmn/smogon). Smogon's own sets, teams and texts are
not, so none of those are used here.
"""
import json, os, pathlib, re, ssl, sys, urllib.request

HERE = pathlib.Path(__file__).parent
sys.path[:0] = [str(HERE.parent / 'pico')]
import strong_teams
from random_teams import MOVE_NAMES, NAMES, showdown_id

MONTHS = 'https://www.smogon.com/stats/'
FILE = '/chaos/gen1ou-1500.json'
LEAST = 0.01                                    # leave out what fewer than 1 in 100 do


def shares(counts, total, known):
    """{id: how many of them do this}, the most common first"""
    found = {showdown_id(name): round(n / total, 3) for name, n in counts.items()
             if showdown_id(name) in known and n / total >= LEAST}
    return dict(sorted(found.items(), key=lambda x: -x[1]))


def get(address):
    safe = ssl.create_default_context()
    if not safe.get_ca_certs() and os.path.exists('/etc/ssl/cert.pem'):     # Python on a Mac may not find these
        safe.load_verify_locations('/etc/ssl/cert.pem')
    with urllib.request.urlopen(address, timeout=60, context=safe) as f:
        return f.read()


def newest():
    return sorted(set(re.findall(r'href="(\d{4}-\d{2})/"', get(MONTHS).decode())))[-1]


def main(source=None):
    """Returns the month, or where the file came from."""
    source = source or newest()
    data = json.loads(get(source if ':' in source else MONTHS + source + FILE))['data']
    usage = {}
    for name, d in sorted(data.items(), key=lambda x: -x[1]['usage']):
        who, total = showdown_id(name), sum(d['Abilities'].values())      # everyone has one "ability": none
        if who in NAMES and total and d['usage'] >= 0.001:
            usage[who] = dict(usage=round(d['usage'], 4), moves=shares(d['Moves'], total, MOVE_NAMES),
                              mates=shares(d['Teammates'], total, NAMES))
    if len(usage) < 30 or not all(d['moves'] for d in usage.values()):
        raise ValueError('these statistics are not complete')
    lines = ',\n'.join('%s: %s' % (json.dumps(who), json.dumps(d)) for who, d in usage.items())
    new = HERE / 'usage.new'
    new.write_text('{\n%s\n}\n' % lines, encoding='utf-8')
    new.replace(HERE / 'usage.json')
    strong_teams.USAGE.clear()
    strong_teams.USAGE.update(usage)
    return source


def update():
    """For play.py --latest. Without internet it goes on with the statistics it has."""
    try:
        print('Strong teams now use the statistics for %s.' % main())
    except (OSError, ValueError, KeyError, IndexError) as e:
        print('Could not get new statistics (%s), so it keeps the ones it has.' % e)


if __name__ == '__main__':
    print('%s: %d Pokemon' % (main(*sys.argv[1:]), len(strong_teams.USAGE)))
