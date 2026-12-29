"""What a Pokemon can be, and what it can know, in the English Red, Blue and Yellow and Pokemon Stadium.

legal_data.json has where each Pokemon can be caught or got and at which level, what it knows then, and what it
learns later. It is made by make_legal_data.py. Moves that only Gen 2 games can teach do not count.
"""
import collections, functools, json, pathlib

from gen1_duel import NOT_FOR_US

HERE = pathlib.Path(__file__).parent
DATA = json.loads((HERE / 'legal_data.json').read_text(encoding='utf-8')) if (HERE / 'legal_data.json').exists() else {}
OURS = {name for name, m in json.loads((HERE.parent / 'moves_with_pp.json').read_text(encoding='utf-8')).items()
        if m['id'] and m['id'] not in NOT_FOR_US}
NOTHING = frozenset()


def family(name):
    """The Pokemon and what it evolved from, the first one first."""
    before = DATA[name]['from']
    return (family(before) if before else []) + [name]


@functools.lru_cache(None)
def reach(name, level, wanted=frozenset()):
    """The largest parts of the wanted moves it can know at this level. Empty if it cannot exist at this level.

    This lives every life the Pokemon can have: caught at some stage, and evolved as early or as late as possible.
    """
    stages, lives = [DATA[n] for n in family(name)], set()
    learned = [collections.defaultdict(frozenset) for _ in stages]      # by level, at each stage
    for stage, by_level in zip(stages, learned):
        for at, move in stage['levels']:
            if move in wanted:
                by_level[at] |= {move}
    news = {level, *(s['at'] for s in stages), *(at for by_level in learned for at in by_level)}
    for first, stage in enumerate(stages):
        taught = wanted.intersection(m for s in stages[first:] for m in s['machines'])
        for start, moves in stage['starts']:
            if start > level:
                continue
            now_at = {(first, wanted.intersection(moves))}
            # Nothing new happens at the other levels
            for now in sorted(at for at in news | {start, start + 1} if start <= at <= level):
                after = set()
                for s, known in now_at:
                    grown = now > start                     # it reached this level with us, and did not start there
                    if grown:
                        known |= learned[s].get(now, NOTHING)
                    after.add((s, known))
                    while s + 1 < len(stages):
                        needs = stages[s + 1]['at']         # 0 for a stone or a trade
                        if needs and (not grown or now < needs):
                            break
                        grown = grown and not needs         # one evolution per level, but a stone works any time
                        s += 1
                        known |= learned[s].get(now, NOTHING)
                        after.add((s, known))
                now_at = after
            lives |= {known | taught for s, known in now_at if s == len(stages) - 1}
    return {k for k in lives if not any(k < other for other in lives)}


@functools.lru_cache(None)
def lowest(name):
    """The lowest level it can have."""
    return next(level for level in range(2, 101) if reach(name, level))


def can_know(name, level, moves):
    return frozenset(moves) in reach(name, level, frozenset(moves))


def problem(name, level, moves):
    """What is impossible about this Pokemon, or None."""
    if name not in DATA:
        return '%s is not a Pokemon' % name
    if not lowest(name) <= level <= 100:
        return '%s cannot be level %d, only %d to 100' % (name, level, lowest(name))
    never = [m for m in moves if not can_know(name, level, [m])]
    if never:
        return '%s cannot know %s at level %d' % (name, ' or '.join(never), level)
    if len(set(moves)) < len(moves):
        return '%s knows a move twice' % name
    if not can_know(name, level, moves):
        return '%s cannot know %s together at level %d' % (name, ', '.join(moves), level)


def fit(name, level, moves=(), among=OURS):
    """Up to four moves it can know together: those of the given ones, then the last ones it learned by itself."""
    learned = [m for stage in family(name) for m in sum((s[1] for s in DATA[stage]['starts']), [])]
    learned += [m for at, m in sorted((x for stage in family(name) for x in DATA[stage]['levels']), key=lambda x: x[0])]
    picked = []
    for m in [*moves, *reversed(learned)]:
        if len(picked) < 4 and m in among and m not in picked and can_know(name, level, picked + [m]):
            picked.append(m)
    return picked
