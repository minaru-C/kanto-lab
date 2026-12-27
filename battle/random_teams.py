"""Random but sensible teams, made the way Pokemon Showdown makes them for its Gen 1 Random Battles.

random_sets.json and the rules here come from Pokemon Showdown (MIT license, see licenses/pokemon-showdown.txt):
data/random-battles/gen1 at c211813aa69765bfdd4d8fa7392496901f3214f0. The levels in it make weak Pokemon as good
as strong ones. Two things differ: sets do without the moves our side cannot have, and everything is possible at the
level it has (see legal.py), where Showdown lets a Mewtwo be level 60.
"""
import json, pathlib, random

import legal

HERE = pathlib.Path(__file__).parent
table = lambda path: json.loads(path.read_text(encoding='utf-8'))
SETS = table(HERE / 'random_sets.json')
SPECIES = table(HERE.parent / 'species_to_cr_type_growth_base_stats.json')


def showdown_id(name):
    """Showdown's way to write a name: Mr. Mime is mrmime, Nidoran♀ is nidoranf."""
    name = name.lower().replace('♀', 'f').replace('♂', 'm').replace('hi_jump', 'highjump')
    return ''.join(c for c in name if c.isascii() and c.isalnum())


NAMES = {showdown_id(name): name for name in SPECIES}
MOVE_NAMES = {showdown_id(name): name for name in legal.OURS}
TOO_STRONG = {'mewtwo', 'mew'}                  # left out when all have the same level. Players do without them too

# Common strong attacks: (types they are good against, types that resist them, types they cannot hurt)
ATTACKS = {
    'Electric': ({'Water', 'Flying'}, {'Electric', 'Grass', 'Dragon'}, {'Ground'}),
    'Psychic': ({'Fighting', 'Poison'}, {'Psychic'}, set()),
    'Water': ({'Fire', 'Ground', 'Rock'}, {'Water', 'Grass', 'Dragon'}, set()),
    'Ice': ({'Grass', 'Ground', 'Flying', 'Dragon'}, {'Water', 'Ice'}, set()),
    'Ground': ({'Fire', 'Electric', 'Poison', 'Rock'}, {'Grass', 'Bug'}, {'Flying'}),
    'Fire': ({'Grass', 'Ice', 'Bug'}, {'Fire', 'Water', 'Rock', 'Dragon'}, set()),
}


def types(who):
    return set(SPECIES[NAMES[who]][1:3])


def weaknesses(who):
    own = types(who)
    return [a for a, (good, bad, never) in ATTACKS.items() if not own & never and len(own & good) > len(own & bad)]


def moveset(who, level, r=random):
    """Up to four of the Pokemon's good moves, or the last ones it learned if it is too young for those."""
    sets = {kind: [m for m in moves if m in MOVE_NAMES] for kind, moves in SETS[who].items() if kind != 'level'}
    combo, picked = SETS[who].get('comboMoves', []), []

    def add(moves):
        for m in moves:
            if len(picked) < 4 and MOVE_NAMES[m] not in picked and legal.can_know(NAMES[who], level, picked + [MOVE_NAMES[m]]):
                picked.append(MOVE_NAMES[m])
    if combo and combo == sets['comboMoves'] and r.random() < 0.5 and legal.can_know(NAMES[who], level, [MOVE_NAMES[m] for m in combo]):
        add(combo)                              # these only make sense together
    if sets.get('exclusiveMoves'):
        add([r.choice(sets['exclusiveMoves'])])
    add(sets.get('essentialMoves', []))
    for kind in ('moves', 'exclusiveMoves', 'comboMoves'):      # the last two only if we had to leave moves out
        add(r.sample(sets.get(kind, []), len(sets.get(kind, []))))
    picked = legal.fit(NAMES[who], level, picked)
    r.shuffle(picked)
    return picked


def levels(team, level=None, same=False):
    """Everyone's level if the strongest has this one, or their own. None if one would have to be a lot stronger than
    it should be to exist at all. same: everyone has this level, so strong Pokemon are not held back."""
    if same:
        return [level] * len(team) if all(legal.lowest(NAMES[who]) <= level for who in team) else None
    top, result = max(SETS[who]['level'] for who in team), []
    for who in team:
        fair = max(2, round(SETS[who]['level'] * level / top)) if level else SETS[who]['level']
        lowest = legal.lowest(NAMES[who])
        if lowest > (level or 100) or lowest > max(fair + 1, fair * 1.1):
            return None
        result.append(max(fair, lowest))
    return result


def random_team(size=6, level=None, r=random, same=False):
    """[(name, level, moves), ...] for play.build_team(), with the strongest Pokemon at this level, or all (same)."""
    most = max(1, round(2 * size / 6))          # of one type, or weak to the same attack
    pool = [who for who in SETS if any(m in MOVE_NAMES for m in SETS[who].get('moves', []))]        # all but Ditto
    if same:
        pool = [who for who in pool if who not in TOO_STRONG]
    r.shuffle(pool)
    team, left, kinds, weak, top = [], [], [], [], 0
    for who in pool:
        if len(team) == size:
            break
        if not levels(team + [who], level, same):
            continue
        own = SETS[who]['level']
        if (any(kinds.count(t) >= most for t in types(who)) or any(weak.count(a) >= most for a in weaknesses(who))
                or own == 100 and top):
            left.append(who)
            continue
        team.append(who)
        kinds += types(who)
        weak += weaknesses(who)
        top += own == 100
    for who in left + pool * size:              # at the lowest levels there are not enough, so some come twice
        if len(team) < size and levels(team + [who], level, same):
            team.append(who)
    return [(NAMES[who], now, moveset(who, now, r)) for who, now in zip(team, levels(team, level, same))]
