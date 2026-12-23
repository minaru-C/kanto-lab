"""Random but sensible teams, made the way Pokemon Showdown makes them for its Gen 1 Random Battles.

random_sets.json and the rules here come from Pokemon Showdown (MIT license, see licenses/pokemon-showdown.txt):
data/random-battles/gen1 at c211813aa69765bfdd4d8fa7392496901f3214f0. The levels in it make weak Pokemon as good
as strong ones. Two things differ: sets do without the moves our side cannot have, and like all our Pokemon
these have average DVs and no stat experience, where Showdown gives everything the maximum.
"""
import json, pathlib, random

from gen1_duel import NOT_FOR_US

HERE = pathlib.Path(__file__).parent
table = lambda path: json.loads(path.read_text(encoding='utf-8'))
SETS = table(HERE / 'random_sets.json')
SPECIES = table(HERE.parent / 'species_to_cr_type_growth_base_stats.json')
MOVES = table(HERE.parent / 'moves_with_pp.json')


def showdown_id(name):
    """Showdown's way to write a name: Mr. Mime is mrmime, Nidoran♀ is nidoranf."""
    name = name.lower().replace('♀', 'f').replace('♂', 'm').replace('hi_jump', 'highjump')
    return ''.join(c for c in name if c.isascii() and c.isalnum())


NAMES = {showdown_id(name): name for name in SPECIES}
MOVE_NAMES = {showdown_id(name): name for name, m in MOVES.items() if m['id'] not in NOT_FOR_US}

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


def moveset(who, r=random):
    """Up to four of the Pokemon's good moves."""
    sets = {kind: [m for m in moves if m in MOVE_NAMES] for kind, moves in SETS[who].items() if kind != 'level'}
    combo, picked = SETS[who].get('comboMoves', []), []

    def add(moves):
        for m in moves:
            if m not in picked and len(picked) < 4:
                picked.append(m)
    if combo and combo == sets['comboMoves'] and r.random() < 0.5:
        add(combo)                              # these only make sense together
    if sets.get('exclusiveMoves'):
        add([r.choice(sets['exclusiveMoves'])])
    add(sets.get('essentialMoves', []))
    for kind in ('moves', 'exclusiveMoves', 'comboMoves'):      # the last two only if we had to leave moves out
        add(r.sample(sets.get(kind, []), len(sets.get(kind, []))))
    r.shuffle(picked)
    return [MOVE_NAMES[m] for m in picked]


def random_team(size=6, r=random):
    """[(name, level, moves), ...] for opponents.scaled() and play.build_team()."""
    most = max(1, round(2 * size / 6))          # of one type, or weak to the same attack
    pool = [who for who in SETS if any(m in MOVE_NAMES for m in SETS[who].get('moves', []))]        # all but Ditto
    r.shuffle(pool)
    team, left, kinds, weak, top = [], [], [], [], 0
    for who in pool:
        if len(team) == size:
            break
        level = SETS[who]['level']
        if (any(kinds.count(t) >= most for t in types(who)) or any(weak.count(a) >= most for a in weaknesses(who))
                or level == 100 and top):
            left.append(who)
            continue
        team.append(who)
        kinds += types(who)
        weak += weaknesses(who)
        top += level == 100
    team += left[:size - len(team)]
    return [(NAMES[who], SETS[who]['level'], moveset(who, r)) for who in team]
