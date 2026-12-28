"""Make many teams at once and store them on the Pico, so it brings a new one to every battle by itself.

pico/gen1_teams.py and pico/gen1_gauntlet.py read the files and explain what is in them.
"""
import binascii, functools, multiprocessing, os, random, struct, time

import legal
import trade_builder as tb
from battle_link import Engine                  # this one also finds the folder with the Pico's code
import gen1_gauntlet
from gen1_duel import party_of
from gen1_teams import HEAD, MON, PPS
from opponents import ELITE_FOUR, GAUNTLET, SKILLS, TRAINERS, lowest_level, quality, scaled
from random_teams import SETS, showdown_id
from strong_teams import new_team, weakness

TEAMS, BEST = 1000, 200                         # how many to store. More of the best ones would not be the best
LEVEL = 50                                      # moves and Pokemon that are possible from this level on
GROWTH = ['Medium Fast', 'Medium Slow', 'Fast', 'Slow']
TRAINING = {'trainer': 0, 'wild': 0, 'trained': 1, 'max': 2}
CHUNK = 1024
POOL, ROUNDS = 8, ((3, 10), (1, 20))          # teams to try for each one we keep. (how many to keep, rivals), twice


@functools.lru_cache(None)
def earliest(name, moves):
    """The lowest level at which it can know these moves together."""
    return next(level for level in range(legal.lowest(name), 101) if legal.can_know(name, level, moves))


def different(kind, count, size, level):
    """`count` teams, no two with the same Pokemon"""
    seen, teams = set(), []
    for _ in range(50 * count):
        team = new_team(kind, size, level)
        who = frozenset(mon[0] for mon in team)
        if who not in seen:
            seen.add(who)
            teams.append(team)
            if len(teams) == count:
                break
    return teams                                # fewer at the lowest levels, where there are not many Pokemon


def _test(job):
    """How weak some teams are. Runs in several processes at once."""
    global engine
    engine = globals().get('engine') or Engine()
    parties, rivals = job
    return [weakness(engine, ours, rivals) for ours in parties]


def strongest(count, size, level, stats, show=print):
    """The best of many strong teams. All play against the same rivals, and the better ones again against others."""
    import play                                 # it imports this file too
    party = lambda team: party_of(play.build_team(team, stats=stats))
    teams, start = different('strong', POOL * count, size, level), time.time()
    with multiprocessing.Pool(max(1, (os.cpu_count() or 2) - 2)) as pool:
        for keep, rivals in ROUNDS:
            rivals = [party(new_team('strong', size, level)) for _ in range(rivals)]
            parties, scores = [party(team) for team in teams], []
            jobs = [(parties[i:i + 20], rivals) for i in range(0, len(parties), 20)]
            for part in pool.imap(_test, jobs):
                scores += part
                if len(scores) % 1000 == 0 or len(scores) == len(teams):
                    show('  tested %d of %d teams (%d s)' % (len(scores), len(teams), time.time() - start))
            order = sorted(range(len(teams)), key=scores.__getitem__)
            teams = [teams[i] for i in order[:keep * count]]
    random.shuffle(teams)
    return teams


def make_all(kind, size, level, stats, count=None, show=print):
    if kind == 'best':
        return strongest(count or BEST, size, level, stats, show)
    return different(kind, count or TEAMS, size, level)


def pack(teams, kind, stats, think=3000, name='RANDOM', r=random):
    """The file for the Pico."""
    import play
    base, ids, types = (play.table(f) for f in ('species_to_cr_type_growth_base_stats.json', 'species.json', 'type.json'))
    rows, mons = {}, b''
    for team in teams:
        for who, _, moves in team:
            row = rows.setdefault(who, len(rows))
            _, dvs = quality(stats, who, 100, base[who][3], r)
            usual = SETS[showdown_id(who)]['level'] if kind == 'mixed' else 100
            numbers = [play.MOVES[m]['id'] for m in moves] + [0] * (4 - len(moves))
            mons += bytes([row, *numbers, dvs[0] << 4 | dvs[1], dvs[2] << 4 | dvs[3], usual, earliest(who, tuple(moves))])
    table = b''
    for who in rows:
        rate, a, b, growth, stat = base[who]
        table += bytes([ids[who], types[a], types[b], rate, *(stat[k] for k in ('HP', 'Attack', 'Defense', 'Speed', 'Special')),
                        GROWTH.index(growth), legal.lowest(who), *tb.get_mon_nickname(who, play.BYTES)])
    pps = bytearray(PPS)
    for m in play.MOVES.values():
        if 0 < m['id'] < PPS:
            pps[m['id']] = m['max_pp']
    size = len(teams[0])
    assert all(len(team) == size for team in teams) and len(mons) == len(teams) * size * MON
    head = struct.pack(HEAD, b'KLT1', 0, len(teams), think, size, len(rows), TRAINING[stats],
                       bytes(tb.get_TRAINER_name(name, play.BYTES)))
    rest = head[8:] + table + pps + mons
    return head[:4] + struct.pack('<I', binascii.crc32(rest)) + rest


def gauntlet(level=None, skill=None, stats='trainer'):
    """The file with the trainers of the gauntlet. The same settings always give the same file."""
    import play
    lowest = max(lowest_level(TRAINERS[name][1]) for name in GAUNTLET)
    if level and level < lowest:
        raise ValueError('the lowest level for the gauntlet is %d' % lowest)
    before, rest = random.getstate(), b''
    random.seed('gauntlet')                     # for random DVs
    for name in GAUNTLET:
        usual, team = TRAINERS[name]
        rest += struct.pack('<H', SKILLS[skill or usual])
        rest += play.build_team(scaled(team, level) if level else team, name.upper(), stats)
    random.setstate(before)
    head = struct.pack(gen1_gauntlet.HEAD, b'KLG1', 0, len(GAUNTLET), ELITE_FOUR)
    rest = head[8:] + rest
    return head[:4] + struct.pack('<I', binascii.crc32(rest)) + rest


def send(ask, data, show=print):
    """Copy the file to the Pico. It keeps the old one until all of the new one has arrived."""
    for at in range(0, len(data), CHUNK):
        ask('STORE %d %s' % (at, data[at:at + CHUNK].hex()))
        if at // CHUNK % 10 == 9:
            show('  %d%% copied' % (100 * at // len(data)))
    ask('STORED')
