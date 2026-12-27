"""Are our teams possible in the real games? Needs no ROM. With your Red (RED_ROM or red.gb) it also compares
legal_data.json with the cartridge."""
import argparse, os, pathlib, random, sys, tempfile

import play                                     # first, because it finds the other folders
import legal
import team_store
from gen1_duel import POKEDEX, check_team, party_of
from gen1_teams import Teams, check
from opponents import DIFFICULTIES, SKILLS, STATS, TEAMS, TRAINERS, VITAMINS, lowest_level, most_stat_exp, scaled
from random_teams import NAMES, TOO_STRONG, random_team
from strong_teams import USAGE, strong_team

MOVE = {name: m['id'] for name, m in play.MOVES.items()}
TABLE = play.table('species_to_cr_type_growth_base_stats.json')
word = lambda b, i: b[i] << 8 | b[i + 1]
pointer = lambda rom, i: rom[i] | rom[i + 1] << 8


def known_cases():
    possible = [
        ('Mew', 5, ['Pound', 'Psychic', 'Soft_Boiled']),        # from an event, and TMs work at any level
        ('Electrode', 3, ['Tackle', 'Screech', 'Sonic_Boom']),  # someone in Cinnabar trades one for a Raichu of any level
        ('Machamp', 16, ['Karate_Chop']),                       # the same in Yellow, for a Cubone
        ('Pidgeotto', 9, ['Gust', 'Sand_Attack']),              # wild in Yellow
        ('Pikachu', 5, ['Surf']),                               # from Pokemon Stadium
        ('Venusaur', 32, ['Razor_Leaf', 'Vine_Whip', 'Leech_Seed', 'Swords_Dance']),
        ('Venusaur', 41, ['Growth']), ('Venusaur', 42, ['Sleep_Powder']),
        ('Eevee', 30, ['Tackle', 'Sand_Attack', 'Quick_Attack', 'Bite']),
        ('Mewtwo', 70, ['Psychic', 'Recover', 'Barrier', 'Swift']),
    ]
    impossible = [
        ('Venusaur', 5, ['Tackle']), ('Ivysaur', 15, ['Tackle']), ('Kangaskhan', 3, ['Comet_Punch']), ('Mewtwo', 69, ['Psychic']),
        ('Bulbasaur', 26, ['Razor_Leaf']),                      # learns it at 27
        ('Venusaur', 41, ['Sleep_Powder']),                     # Ivysaur learns it at 41 too late, and evolves one level later
        ('Nidoking', 22, ['Thrash']),                           # Showdown allows it: there are no wild ones that start with it
        ('Eevee', 40, ['Tackle', 'Growl']),                     # each is possible, but one in Red and one in Yellow
        ('Mewtwo', 70, ['Confusion']),                          # forgotten before it is caught
        ('Dragonite', 62, ['Barrier']), ('Charmander', 100, ['Surf']), ('Mew', 5, ['Pound', 'Pound']), ('MissingNo.', 5, []),
    ]
    for mon in possible:
        assert not legal.problem(*mon), legal.problem(*mon)
    for mon in impossible:
        assert legal.problem(*mon), mon
    return '%d known cases' % len(possible + impossible)


def teams():
    r, n, one = random.Random(4), 0, legal.problem
    for name, (_, team) in TRAINERS.items():
        for level in [None, *range(lowest_level(team), 101)]:
            mons = scaled(team, level) if level else team
            assert not any(one(*mon) for mon in mons), (name, level, mons)
            assert level is None or max(mon[1] for mon in mons) == level and len(mons) <= len(team), (name, level, mons)
            check_team(play.build_team(mons, 'TEST', r.choice(list(STATS)))); n += 1
        try: scaled(team, lowest_level(team) - 1); assert 0, name
        except ValueError: pass
    for i in range(3000):
        size, level = i % 6 + 1, r.choice((None, 2, 3, 5, r.randint(2, 100)))
        mons = random_team(size, level, r)
        assert len(mons) == size and not any(one(*mon) for mon in mons) and all(len(mon[2]) == 4 for mon in mons), mons
        assert max(mon[1] for mon in mons) == level or not level, (level, mons)
        assert len({mon[0] for mon in mons}) == size, mons
        check_team(play.build_team(mons, 'RANDOM', r.choice(list(STATS)))); n += 1
    return '%d trainer and random teams' % n


def stronger():
    """Teams where everyone has the same level, up to the best ones if the engine is there to choose them."""
    r, n = random.Random(8), 0
    has_engine = (pathlib.Path(__file__).parent / 'native/box.dylib').exists()
    for kind in ('even', 'strong', 'best')[:2 + has_engine]:
        for i in range(60 if kind == 'best' else 1500):
            size, level = i % 6 + 1, r.choice((None, 2, 3, 5, r.randint(2, 100)))
            args = argparse.Namespace(opponent='random', difficulty=None, team=kind, skill=None, size=size, level=level,
                                      stats=r.choice(list(STATS)))
            name, next_team, skill, got = play.opponent(args)
            random.seed(i); mons = next_team()
            assert (name, skill, got) == ('RANDOM', 'expert', kind) and len(mons) == size, mons
            assert {mon[1] for mon in mons} == {level or 100} and len({mon[0] for mon in mons}) == size, (level, mons)
            assert not any(legal.problem(*mon) for mon in mons) and all(len(mon[2]) == 4 for mon in mons), mons
            assert not {NAMES[who] for who in TOO_STRONG} & {mon[0] for mon in mons}, mons
            check_team(play.build_team(mons, 'RANDOM', args.stats)); n += 1
    often = [mon[0] for _ in range(500) for mon in strong_team(6, 100, r)]
    assert often.count('Tauros') > 350 and often.count('Snorlax') > 250 and len(set(often)) > 30, 'not what players use'
    for who, d in USAGE.items():
        assert not set(d['mates']) - set(NAMES) and who not in d['mates'] and all(0 < x <= 1.001 for x in d['moves'].values()), who
    for name, (kind, skill) in DIFFICULTIES.items():
        assert kind in TEAMS and skill in SKILLS
        if kind != 'best' or has_engine:
            args = argparse.Namespace(opponent='random', difficulty=name, team=None, skill=None, size=3, level=50, stats='trainer')
            assert play.opponent(args)[2:] == (skill, kind)
            args.team, args.skill = 'even', 'easy'      # these win over the difficulty
            assert play.opponent(args)[2:] == ('easy', 'even')
    return '%d stronger teams%s' % (n, '' if has_engine else ', without the best ones: they need the engine')


def stored():
    """The teams the Pico makes from its file, at any size and level. Are they possible, and as the Mac would make them?"""
    r, n, path = random.Random(6), 0, os.path.join(tempfile.mkdtemp(), 'teams.bin')
    move = {i: name for name, i in MOVE.items()}
    for kind, stats in (('mixed', 'wild'), ('even', 'max'), ('strong', 'trainer'), ('strong', 'trained')):
        made = team_store.make_all(kind, 6, 50, stats, 300)
        assert len(made) == len({frozenset(mon[0] for mon in team) for team in made}) == 300, kind
        with open(path, 'wb') as f:
            f.write(team_store.pack(made, kind, stats))
        check(path); file, at = Teams(path), 0
        for i in range(1500):
            size, level = i % 6 + 1, r.choice((50, 100, r.randint(50, 100), r.randint(2, 49)))
            block, after = file.draw(at, size, level); check_team(block)
            assert after == (at + 1) % 300 or level < 50 and after != at, 'teams were left out'
            at, mons = after, [(play.BY_NUMBER[m[0]], m[33], [move[k] for k in m[8:12]]) for m in party_of(block)]
            assert len(mons) == size == len({mon[0] for mon in mons}) and not any(legal.problem(*mon) for mon in mons), mons
            top = max(mon[1] for mon in mons)
            assert top == level or level < 50, (kind, level, mons)
            assert kind == 'mixed' or level < 50 or {mon[1] for mon in mons} == {level}, mons
            dvs = iter([(m[27] >> 4, m[27] & 15, m[28] >> 4, m[28] & 15) for m in party_of(block)]); real = play.quality
            play.quality = lambda *a: (real(*a)[0], next(dvs))
            try: assert block == play.build_team(mons, 'RANDOM', stats), mons
            finally: play.quality = real
            n += 1
    data = bytearray(open(path, 'rb').read()); data[-7] ^= 4
    for damaged in (data, data[:-1], b'', b'KLT1'):
        with open(path, 'wb') as f: f.write(damaged)
        try: check(path); assert 0, 'took a damaged file'
        except ValueError: pass
    return '%d teams from the Pico\'s own file' % n


def stats():
    """The numbers in the finished Pokemon, worked out a second time the way the game does it."""
    random.seed(7); seen = {kind: [set(), set()] for kind in STATS}
    for kind in STATS:
        for who in legal.DATA:
            for level in {legal.lowest(who), 50, 75, 100} - set(range(legal.lowest(who))):
                mon = party_of(play.build_team([(who, level, legal.fit(who, level))], 'TEST', kind))[0]
                exp, dvs = [word(mon, 17 + 2 * i) for i in range(5)], [mon[27] >> 4, mon[27] & 15, mon[28] >> 4, mon[28] & 15]
                hp = sum((dv & 1) << 3 - i for i, dv in enumerate(dvs))
                for i, (base, dv) in enumerate(zip(TABLE[who][4].values(), [hp] + dvs)):
                    root = next(k for k in range(256) if k * k >= exp[i] or k == 255)
                    want = ((base + dv) * 2 + root // 4) * level // 100 + (level + 10 if i == 0 else 5)
                    assert word(mon, 34 + 2 * i) == want, (who, level, kind, i)
                assert word(mon, 1) == word(mon, 34)
                seen[kind][0] |= set(exp); seen[kind][1] |= set(dvs)
                assert kind != 'max' or level < 100 or exp == [65535] * 5
    assert seen['trainer'] == [{0}, {8, 9}] and seen['wild'] == [{0}, set(range(16))]
    assert seen['trained'] == [{VITAMINS}, set(range(16))] and seen['max'][1] == {15} and min(seen['max'][0]) >= VITAMINS
    assert VITAMINS < most_stat_exp('Pidgey', 5, 'Medium Slow') < 26000 and most_stat_exp('Pidgey', 50, 'Medium Slow') == 65535
    return 'DVs, stat experience and stats of every Pokemon'


def cartridge(rom):
    """legal_data.json has Yellow too, so everything in Red must be in it, but not the other way around."""
    move = {i: name for name, i in MOVE.items()}
    who = {POKEDEX[i - 1]: name for i, name in play.BY_NUMBER.items()}
    machines = rom[0x13773:0x13773 + 55]
    index = {POKEDEX[i]: i for i in range(190) if POKEDEX[i]}
    for dex, i in index.items():
        d = legal.DATA[who[dex]]
        base = rom[0x425B:0x425B + 28] if dex == 151 else rom[0x383DE + 28 * (dex - 1):][:28]
        flags = int.from_bytes(base[20:27], 'little')
        red = {move[m] for j, m in enumerate(machines) if flags >> j & 1}
        assert red <= set(d['machines']), who[dex]
        at = 0x34000 + pointer(rom, 0x3B05C + 2 * i)
        while rom[at]:                          # 1: at a level, 2: with a stone, 3: by trading
            size = 4 if rom[at] == 2 else 3
            after = legal.DATA[who[POKEDEX[rom[at + size - 1] - 1]]]
            assert after['from'] == who[dex] and after['at'] == (rom[at + 1] if rom[at] == 1 else 0), who[dex]
            at += size
        at += 1
        while rom[at]:
            assert [rom[at], move[rom[at + 1]]] in d['levels'], (who[dex], rom[at], move[rom[at + 1]])
            at += 2
    wild = 0
    for i in range(248):                        # grass and water of every map
        at = 0x8000 + pointer(rom, 0xCEEB + 2 * i)
        for _ in range(2):
            rate = rom[at]; at += 1
            for _ in range(10 if rate else 0):
                name = who[POKEDEX[rom[at + 1] - 1]]
                assert legal.lowest(name) <= rom[at], (name, rom[at]); at += 2; wild += 1
    return 'the same as the cartridge: moves, machines, evolutions and %d places with wild Pokemon' % wild


if __name__ == '__main__':
    print(known_cases()); print(teams()); print(stronger()); print(stored()); print(stats())
    rom = pathlib.Path(os.environ.get('RED_ROM', pathlib.Path(__file__).parent.parent / 'red.gb'))
    print(cartridge(rom.read_bytes()) if rom.exists() else 'No Red to compare with')
