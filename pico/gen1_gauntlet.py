"""The gauntlet: every gym leader, then the Elite Four and the champion, one after the other and without the Mac.

Beat a trainer and the next one is waiting. Lose to a gym leader and you try again. Lose to the Elite Four or the
champion and you start again at the first of them, as in the game. The Pico remembers how far you are without power.

battle/team_store.py makes the file: HEAD, and then an ENTRY for every trainer. Plain Python with no hardware in it.
"""
import struct

from gen1_battle import BATTLE
from gen1_duel import WIN, check_team

HEAD = "<4sIBB"                 # b"KLG1", checksum of the rest, how many trainers, which one is the first of the Elite Four
ENTRY = 2 + 415                 # how far the AI thinks, and the team as in team.bin


class Gauntlet:
    """Brings the next trainer when the player has won, until the Mac chooses another opponent."""

    def __init__(self, trade, opponent, folder=""):
        self.trade, self.opponent = trade, opponent
        self.file, self.notes = folder + "gauntlet.bin", folder + "gauntlet.txt"
        self.on = False
        self.at = 0                             # how many trainers are beaten, so also which one is next
        self.lost = 0                           # battles lost since the start
        self.done = 0                           # how many times the champion was beaten
        self.fought = 0
        try:
            with open(self.notes) as f:
                on, self.at, self.lost, self.done = [int(x) for x in f.read().split()]
            if on:
                self.deal()
                self.on = True
        except Exception:                       # no gauntlet yet, or damaged. The Pico still has its last team
            pass

    def save(self):
        with open(self.notes, "w") as f:
            f.write("%d %d %d %d" % (int(self.on), self.at, self.lost, self.done))

    def deal(self):
        """Bring trainer number `at`."""
        start = struct.calcsize(HEAD)
        with open(self.file, "rb") as f:
            _, _, self.count, self.four = struct.unpack(HEAD, f.read(start))
            self.at = min(self.at, self.count - 1)
            f.seek(start + self.at * ENTRY)
            entry = f.read(ENTRY)
        team = entry[2:]
        check_team(team)
        self.trade.load_team(team)
        self.opponent.think = struct.unpack("<H", entry[:2])[0]
        self.fought = self.trade.battles

    def go(self, new):
        """Play the gauntlet from now on. new: from the start, otherwise from where the player was."""
        if self.trade.state == BATTLE:
            raise ValueError("a battle is going on")
        if new:
            self.at = self.lost = 0
        try:
            self.deal()
        except OSError:
            raise ValueError("no gauntlet is stored")
        self.on = True
        self.save()

    def stop(self):
        """The Mac has chosen another opponent. The player can come back to where they were."""
        if self.on:
            self.on = False
            self.save()

    def status(self):
        """For the Mac: is it on, trainers beaten, trainers, battles lost, times finished, is the last battle counted, file"""
        try:
            with open(self.file, "rb") as f:
                _, crc, count, _ = struct.unpack(HEAD, f.read(struct.calcsize(HEAD)))
        except OSError:
            raise ValueError("no gauntlet is stored")
        return "%d %d %d %d %d %d %08x" % (int(self.on), self.at, count, self.lost, self.done,
                                           int(self.trade.battles == self.fought), crc)

    def work(self):
        """After a battle, bring the right trainer. Returns True if the battle counted."""
        trade, duel = self.trade, self.opponent.duel
        if not self.on or trade.battles == self.fought or trade.state == BATTLE:
            return False
        self.fought = trade.battles
        if self.opponent.number != trade.battles or duel is None or not duel.over or duel.ran == 2:
            return False                        # it was cut off, or the Pico had to run: the same trainer again
        if duel.result == WIN and not duel.ran:
            self.at += 1
            if self.at == self.count:
                self.done += 1
                self.at = self.lost = 0
        else:                                   # lost, both teams fainted, or the player ran
            self.lost += 1
            self.at = min(self.at, self.four)
        self.deal()
        self.save()
        return True
