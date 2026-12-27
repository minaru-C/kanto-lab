"""Random teams that are strong and fit together, all at the same level.

strong_team() draws from what good players use (usage.json): the first Pokemon by how popular it is, the next ones also
by how often players put them on a team with the first. best_team() makes many of those, plays each of them against
others with the AI's own search, and keeps the one that does best. So the AI tests its teams before it battles you,
but without knowing yours.
"""
import random

import legal
from gen1_duel import Duel
from random_teams import HERE, MOVE_NAMES, NAMES, SETS, TOO_STRONG, moveset, random_team, table
from review import compare

USAGE = table(HERE / 'usage.json')
TRIES, RIVALS, BATTLES = 24, 10, 80             # teams to try, teams to try them against, battles for each choice


def share(who):
    """How many good teams have it. Those that nobody uses still get a small chance, better if they are strong. At low
    levels only they are left."""
    return USAGE[who]['usage'] if who in USAGE else 0.01 * 0.85 ** (SETS[who]['level'] - 68)


def fits(who, team):
    """How much a player with this team would like to have it."""
    result = share(who)
    for mate in team:
        if mate in USAGE:                       # is it with this one more often than with others?
            result *= (USAGE[mate]['mates'].get(who, 0) + 0.002) / (share(who) + 0.01)
    return result


def moves(who, level, r=random):
    """Four moves that players give it, as far as it can know them at this level."""
    chances = dict(USAGE[who]['moves']) if who in USAGE else {}
    picked = []
    while chances and len(picked) < 4:
        m = r.choices(list(chances), [c * c for c in chances.values()])[0]
        del chances[m]
        if legal.can_know(NAMES[who], level, picked + [MOVE_NAMES[m]]):
            picked.append(MOVE_NAMES[m])
    return legal.fit(NAMES[who], level, picked if len(picked) == 4 else picked + moveset(who, level, r))


def strong_team(size=6, level=100, r=random):
    """[(name, level, moves), ...] for play.build_team()"""
    pool = [who for who in SETS if who not in TOO_STRONG and legal.lowest(NAMES[who]) <= level
            and any(m in MOVE_NAMES for m in SETS[who].get('moves', []))]
    team = []
    while len(team) < size:
        left = [who for who in pool if who not in team] or pool         # at level 2 there are not many
        team.append(r.choices(left, [fits(who, team) for who in left])[0])
    r.shuffle(team)
    return [(NAMES[who], level, moves(who, level, r)) for who in team]


def best_team(engine, party, size=6, level=100, r=random):
    """The best of many strong teams. party: makes the 44-byte Pokemon of a team."""
    search = bytearray(engine.call(0))
    rivals = [party(strong_team(size, level, r)) for _ in range(RIVALS)]
    dice = bytes(r.randrange(253) for _ in range(9))

    def lost(team):
        """The rivals' chances against it, added up"""
        ours = party(team)
        return sum(max(compare(engine, search, Duel(engine, dice, rival, ours), BATTLES).values()) for rival in rivals)
    return min((strong_team(size, level, r) for _ in range(TRIES)), key=lost)


def new_team(kind, size=6, level=None, engine=None, party=None, r=random):
    """A random team of one of the kinds in opponents.TEAMS. engine and party are only for the best ones."""
    if kind == 'mixed':
        return random_team(size, level, r)
    if kind == 'even':
        return random_team(size, level or 100, r, same=True)
    if kind == 'strong':
        return strong_team(size, level or 100, r)
    return best_team(engine, party, size, level or 100, r)
