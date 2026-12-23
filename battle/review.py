"""Look back at a battle: how likely the player was to win before each choice, and what else they could have done.

play.py prints this after every battle. It replays the saved battle, stops before each choice, and plays every
option out a few thousand times with new dice, the way the AI thinks about its own choices. The opponent it
imagines does not know which option the player takes, as in the real game.
"""
from gen1_duel import Duel, party_of
from gen1_battle import RUN

BATTLES = 4000                                  # per option, good to about 2 points
MISTAKE = 5                                     # points. Smaller differences may be chance


class Moment:
    """One choice of the player. raw: the engine's state. chances: {choice: chance to win in %}"""

    def __init__(self, number, raw, chances, chosen):
        self.number, self.raw, self.chances, self.chosen = number, raw, chances, chosen
        self.best = max(chances, key=chances.get)
        self.before = chances[self.best]        # the chance of a player who makes no mistakes from here
        self.lost = 0 if chosen is None else self.before - chances[chosen]

    @property
    def mistake(self):
        return self.lost >= MISTAKE


def compare(engine, search, duel, battles=BATTLES):
    """{choice: player 0's chance to win in %, if they make it now}"""
    b, options, habits = duel.battle, duel.battle.choices(0, duel.kind0), bytearray(20)

    def start(options):
        engine.call(3, search, b.state, b.teams, duel.kind0 | duel.kind1 << 2, bytearray(options), len(options), 1)
    start(options)                              # first find out what the opponent would do
    engine.call(4, search, battles)
    engine.call(6, search, habits)
    chances = {}
    for c in options:                           # then try each option against that
        start([c])
        chances[c] = engine.call(7, search, battles, habits) / 100
    return chances


def review(engine, rng, theirs, ours, swaps, battles=BATTLES):
    """Replay a battle. Returns the finished Duel and a Moment for every choice the player had."""
    duel = Duel(engine, rng, party_of(theirs), party_of(ours))
    search = bytearray(engine.call(0))
    moments = []
    for swap in swaps:
        theirs, ours = swap >> 4, swap & 15
        if duel.over or duel.swaps == 2:        # after a double faint the first swap is only a repeat
            duel.swapped(theirs, ours)
            continue
        chances = compare(engine, search, duel, battles)
        raw, number = duel.battle.raw(), len(duel.log) + 1
        duel.swapped(theirs, ours)
        moments.append(Moment(number, raw, chances, None if RUN in (theirs, ours) else duel.log[-1][0]))
    return duel, moments
