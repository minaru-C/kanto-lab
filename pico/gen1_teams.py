"""Teams stored on the Pico, so it brings a new one to every battle without the Mac.

battle/team_store.py makes the file. A Pokemon in it is 9 bytes, not 44: the stats are worked out here, so the same
teams can battle at any level. Plain Python with no hardware in it, so it runs on the Pico and on the Mac.

The file: HEAD, a ROW for every species in it, the PP of every move, and then the teams.
"""
import gc
import os
import struct
from binascii import crc32
from random import getrandbits

from gen1_battle import BATTLE
from gen1_duel import check_team

HEAD = "<4sIHHBBB11s"           # b"KLT1", checksum of the rest, teams, how far the AI thinks, Pokemon in each team,
                                # species, training, trainer name
ROW = 22                        # number, types, catch rate, 5 base stats, how fast it grows, lowest level, name
PPS = 166                       # by move number
MON = 9                         # species row, 4 moves, DVs, usual level, lowest level with these moves
USUAL, LOWEST = 7, 8            # where those two are. Strong Pokemon can have a lower usual level than weak ones
VITAMINS = 25600                # stat experience from ten vitamins
PATIENCE = 50                   # teams to look through for Pokemon that can have a low level
FILES = {b"KLT1": "teams.bin", b"KLG1": "gauntlet.bin"}     # what the Mac can store, see also gen1_gauntlet.py


def experience(growth, level):
    """How much a Pokemon of this level has. growth: 0 medium fast, 1 medium slow, 2 fast, 3 slow"""
    cube = level * level * level
    if level < 2:
        return 0
    return (cube, 6 * cube // 5 - 15 * level * level + 100 * level - 140, 4 * cube // 5, 5 * cube // 4)[growth]


def pad(data, size, fill):
    return data + bytes([fill]) * (size - len(data))


def check(path):
    """What kind of file it is, one of FILES. A ValueError if it is damaged or not complete."""
    with open(path, "rb") as f:
        head = f.read(8)
        if len(head) < 8 or head[:4] not in FILES:
            raise ValueError("this is not a file with teams")
        crc, part = 0, memoryview(bytearray(1024))      # the same 1 KB again and again: memory is only cleaned up later
        while True:
            n = f.readinto(part)
            if not n:
                break
            crc = crc32(part[:n], crc)
    if crc & 0xFFFFFFFF != struct.unpack("<I", head[4:])[0]:
        raise ValueError("the teams did not arrive complete")
    return head[:4]


class Teams:
    """The file. It stays on flash, and only what is needed is read."""

    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            head = struct.unpack(HEAD, f.read(struct.calcsize(HEAD)))
        _, _, self.count, self.think, self.size, species, self.training, self.trainer = head
        self.pps = struct.calcsize(HEAD) + species * ROW
        self.start = self.pps + PPS

    def draw(self, at, size, level):
        """A team of this many Pokemon, the strongest at this level, from stored team number `at` on.

        Returns (11-byte trainer name + 404-byte party block, number of the next team). A smaller team is part of a
        stored one, a bigger one takes from the next too. If the level is too low for enough of them, some are higher.
        """
        picked, others = [], []
        with open(self.path, "rb") as f:
            for _ in range(min(self.count, PATIENCE)):
                f.seek(self.start + at * self.size * MON)
                mons = [f.read(MON) for _ in range(self.size)]
                at = (at + 1) % self.count
                while mons and len(picked) < size:
                    mon = mons.pop(getrandbits(16) % len(mons))
                    if mon[0] not in [m[0] for m in picked]:
                        (picked if mon[LOWEST] <= level else others).append(mon)
                if len(picked) == size:
                    break
            others.sort(key=lambda mon: mon[LOWEST])
            for mon in others:
                if len(picked) < size and mon[0] not in [m[0] for m in picked]:
                    picked.append(mon)
            top = max([mon[USUAL] for mon in picked])
            species, mons, names = b"", b"", b""
            for mon in picked:
                f.seek(struct.calcsize(HEAD) + mon[0] * ROW)
                row = f.read(ROW)
                f.seek(self.pps)
                pps = f.read(PPS)
                now = max(2, mon[LOWEST], (2 * mon[USUAL] * level + top) // (2 * top))
                species += row[:1]
                mons += self.pokemon(row, mon, pps, now)
                names += row[11:]
        n = len(picked)
        return (self.trainer + bytes([n]) + pad(species + b"\xFF", 7, 0) + pad(mons, 6 * 44, 0)
                + pad(self.trainer * n, 66, 0x50) + pad(names, 66, 0x50)), at

    def pokemon(self, row, mon, pps, level):
        """The 44 bytes of one Pokemon at this level."""
        growth, lowest = row[9], row[10]
        trained = 0
        if self.training == 1:
            trained = VITAMINS
        elif self.training == 2:                # as much as it can have, see most_stat_exp() in battle/opponents.py
            trained = 65535
            if level < 100:
                trained = min(65535, VITAMINS + experience(growth, level + 1) - 1 - experience(growth, lowest))
        root = 0
        while root < 255 and root * root < trained:
            root += 1
        a, b = mon[5], mon[6]
        dvs = [(a >> 4 & 1) << 3 | (a & 1) << 2 | (b >> 4 & 1) << 1 | b & 1, a >> 4, a & 15, b >> 4, b & 15]
        stats = [((row[4 + i] + dvs[i]) * 2 + root // 4) * level // 100 + 5 for i in range(5)]
        stats[0] += level + 5
        moves = mon[1:5]
        return (struct.pack(">BHBBBBB", row[0], stats[0], level, 0, row[1], row[2], row[3]) + moves + b"\0\x01"
                + struct.pack(">I", experience(growth, level))[1:] + struct.pack(">H", trained) * 5 + mon[5:7]
                + bytes([pps[m] for m in moves]) + bytes([level]) + struct.pack(">HHHHH", *stats))


class Stock:
    """Brings the next stored team after every battle, until the Mac chooses an opponent."""

    def __init__(self, trade, opponent, folder=""):
        self.trade, self.opponent, self.folder = trade, opponent, folder
        self.file, self.new, self.notes = folder + "teams.bin", folder + "teams.new", folder + "teams.txt"
        self.on = False
        self.at = self.after = 0                # the team it has now, and the one after that
        self.size = self.level = 0              # what to bring. 0: the same as the player did last time
        self.player = 6, 50
        self.fought = 0
        try:
            with open(self.notes) as f:
                on, self.at, self.size, self.level, n, top = [int(x) for x in f.read().split()]
            self.player = n, top
            if on:
                self.deal()
                self.on = True
        except Exception:                       # nothing stored, or damaged. The Pico still has its last team
            pass

    def save(self):
        with open(self.notes, "w") as f:
            f.write("%d %d %d %d %d %d" % ((int(self.on), self.at, self.size, self.level) + self.player))

    def deal(self):
        """Bring team number `at`."""
        teams = Teams(self.file)
        self.at %= teams.count
        block, self.after = teams.draw(self.at, self.size or self.player[0], self.level or self.player[1])
        check_team(block)
        self.trade.load_team(block)
        self.fought = self.trade.battles
        return teams

    def write(self, at, data):
        """The next part of a new file from the Mac."""
        if self.trade.state == BATTLE:
            raise ValueError("a battle is going on")
        with open(self.new, "ab" if at else "wb") as f:
            if f.seek(0, 2) != at:
                raise ValueError("a part of the teams is missing")
            f.write(data)

    def swap(self):
        """All of the new file has arrived: use it in place of the old one."""
        if self.trade.state == BATTLE:
            raise ValueError("a battle is going on")
        name = self.folder + FILES[check(self.new)]
        os.rename(self.new, name)
        if name == self.file:
            self.at = 0

    def use(self, size, level, player):
        """Bring stored teams from now on. Returns the file."""
        if self.trade.state == BATTLE:
            raise ValueError("a battle is going on")
        self.size, self.level, self.player = size, level, self.opponent.player or player
        try:
            teams = self.deal()
        except OSError:
            raise ValueError("no teams are stored")
        self.on = True
        self.save()
        return teams

    def stop(self):
        """The Mac has chosen an opponent. Keep that one."""
        if self.on:
            self.on = False
            self.save()

    def work(self):
        """After a battle, bring the next team. Returns True if it did."""
        if not self.on or self.trade.battles == self.fought or self.trade.state == BATTLE:
            return False
        self.fought = self.trade.battles
        gc.collect()                            # a team takes up to 50 KB of memory until the next clean-up
        self.player = self.opponent.player or self.player
        self.at = self.after
        self.deal()
        self.save()
        return True
