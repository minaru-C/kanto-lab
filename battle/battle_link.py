"""Watch the battles the Pico plays. It keeps a copy of the battle in step on the Mac, with the same code."""
import pathlib, sys

HERE = pathlib.Path(__file__).parent
sys.path[:0] = [str(HERE / 'native'), str(HERE.parent / 'pico')]
from gen1_duel import Duel, party_of, split
from mac_engine import Engine


class Match:
    """ask(command) sends one line to the Pico and returns the answer."""

    def __init__(self, ask):
        self.ask, self.engine = ask, Engine()
        self.number = self.duel = None
        self.going = False                      # is a battle being played?
        self.swaps = 0

    def poll(self):
        """Catch up with the Pico. Returns True if something happened."""
        number, going, log = (self.ask('GAME') + ' ').split(' ')[:3]
        log, self.going = bytes.fromhex(log), going == '1'
        if number == '0' or (going == '0' and number != self.number):
            return False                        # no battle, or one that ended before we were started
        news = False
        if number != self.number or len(log) < self.swaps:
            self.number, self.swaps, self.duel = number, 0, None
            self.rng, self.theirs = split(bytes.fromhex(self.ask('PARTIES')))
            self.block = bytes.fromhex(self.ask('OURS'))
            self.duel = Duel(self.engine, self.rng, party_of(self.theirs), party_of(self.block))
            news = True
        if self.duel is None:                   # this battle could not be followed
            return False
        for pair in log[self.swaps:]:           # after a restart this replays the battle so far
            self.duel.swapped(pair >> 4, pair & 15)
            self.swaps += 1
            news = True
        self.raw_log = log
        return news
