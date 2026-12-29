"""Our side of a link battle: follows the battle with the engine and chooses our moves.

Plain Python, the same on the Pico and on the Mac. `engine` is pico_engine.Engine on the Pico and
battle/native/mac_engine.Engine on the Mac. Player 0 is the real Game Boy, player 1 is us.
"""
from random import getrandbits

from gen1_trade import (Trade, BLOCK_LEN, NAME_LEN, MONS, PREAMBLE, NO_DATA, LIST_END, PATCH_SPLIT, RANDOM, PARTY,
                        PATCH, check_block)
from gen1_battle import BATTLE, RUN

PASS, MOVE, SWITCH = 0, 1, 2            # kinds of choice. The engine's choices are kind + 4 * number
NONE, WIN, LOSE, TIE = 0, 1, 2, 3       # results, as seen by player 0
NO_ACTION, STRUGGLE = 0xD, 0xE          # what the cable carries when there is no move to choose
SKIP_MOVE, STRUGGLE_MOVE = 0xFF, 165

# Moves our own team must not have. On the player's Game Boy our Counter depends on where the player's
# cursor has been, which the cable does not tell us. The others can turn into Counter.
NOT_FOR_US = {68: "Counter", 102: "Mimic", 118: "Metronome", 119: "Mirror Move", 144: "Transform"}

# Pokedex number for each of the game's internal species numbers (1-190, 0 = glitch slot)
POKEDEX = bytes.fromhex(
    "707320231564225002676c66585e1d1f686f833b97825a485c7b78097f7200003a5f16104f404b71437a6a6b182f3660"
    "4c007e007d526d0038563280000000533095000000543c7c9290918434620000002526191a000093948c8d747500001b"
    "1c8a8b2728858887864229172e3d3e0d0e0f00553933315700000a0b0c440037612a968f8100005900635b0065246e35"
    "69005d3f41111279010349007677000000004d4e1314211e4a898e005100000407050806000000002b2c2d454647")
# the game's type numbers in the engine's order
TYPES = (0, 1, 2, 3, 4, 5, 7, 8, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A)


def party_of(block):
    """The 44-byte Pokemon in an 11-byte trainer name + 404-byte party block."""
    return [bytes(block[MONS + 44 * i:MONS + 44 * i + 44]) for i in range(block[NAME_LEN])]


def check_team(block):
    """Raise ValueError if we could not fight with this team."""
    check_block(block)
    for mon in party_of(block):
        for m in mon[8:12]:
            if m in NOT_FOR_US:
                raise ValueError("our team cannot have " + NOT_FOR_US[m])


def split(raw):
    """Take apart what the Game Boy sends when it sits down: (random numbers, its 415-byte party block)."""
    t = Trade()                         # the trade code knows where each part begins
    t.tx_party, t.tx_patch, t.state = b"", bytes(256), RANDOM
    parts = {RANDOM: bytearray(), PARTY: bytearray(), PATCH: bytearray()}
    for b in raw:
        part = parts.get(t.state)
        if part is None:
            break
        if part or b != PREAMBLE:
            part.append(b)
        t.on_byte(b)
    rng, block, patch = parts[RANDOM], parts[PARTY], parts[PATCH]
    if len(rng) < 10 or len(block) < BLOCK_LEN or bytes(patch).count(bytes([LIST_END])) < 2:
        raise ValueError("the parties did not arrive complete")
    base = MONS                         # put back the 0xFE bytes, which cannot be sent as they are
    for b in patch:
        if b == LIST_END:
            if base != MONS:
                break
            base += PATCH_SPLIT
        elif b and b != PREAMBLE:
            block[base + b - 1] = NO_DATA
    return bytes(rng[:10]), bytes(block[:BLOCK_LEN])


class Battle:
    """The engine's battle. rng: the 9 random bytes both sides share. p0, p1: lists of 44-byte Pokemon."""

    def __init__(self, engine, rng, p0, p1):
        self.engine = engine
        self.teams = teams = bytearray(216)
        self.state = state = bytearray(192)
        for p, party in enumerate((p0, p1)):
            for i, m in enumerate(party):
                t = 108 * p + 18 * i
                for k in range(5):              # HP, attack, defense, speed, special
                    teams[t + 2 * k], teams[t + 2 * k + 1] = m[35 + 2 * k], m[34 + 2 * k]
                teams[t + 10:t + 14] = m[8:12]
                teams[t + 14] = POKEDEX[m[0] - 1]
                teams[t + 15] = TYPES.index(m[5]) | TYPES.index(m[6]) << 4
                teams[t + 16] = m[33]
                s = 88 * p + 32 + 8 * i
                state[s], state[s + 1] = m[2], m[1]
                state[s + 2:s + 6] = m[29:33]
                state[s + 6] = m[4]
                state[88 * p + 80 + i] = i + 1
        state[182:191] = rng[:9]
        self.out = bytearray(16)

    def raw(self):
        return bytes(self.state)

    def choices(self, player, kind):
        n = self.engine.call(2, self.state, player, kind, self.out)
        return list(self.out[:n])

    def update(self, c0, c1):
        """Play one turn. Returns (result, kind of choice player 0 makes next, same for player 1)."""
        r = self.engine.call(1, self.state, self.teams, c0, c1)
        return r & 15, r >> 4 & 3, r >> 6 & 3

    def order(self, player):
        """Party numbers (from 1) in battle order. The first one is fighting."""
        return bytes(self.state[88 * player + 80:88 * player + 86])


class Duel:
    """Keeps the engine in step with the game."""

    def __init__(self, engine, rng, theirs, ours):
        self.battle = Battle(engine, rng, theirs, ours)
        self.log = []                           # every pair of choices, enough to replay the battle
        self.ran = 0                            # 1 = the player ran, 2 = we did
        self._next(self.battle.update(0, 0))

    def _next(self, result):
        self.result, self.kind0, self.kind1 = result
        self.ours = None                        # our choice, not decided yet
        # If both Pokemon fainted, the game asks for our replacement twice.
        self.swaps = 2 if self.kind0 == self.kind1 == SWITCH else 1

    @property
    def over(self):
        return self.result != NONE or self.ran > 0

    def legal(self):
        """What we can choose from.

        Moves on their last PP are left out if there is anything else to do. The game does not count our PP,
        so its Disable can hit a move we have used up. The engine's cannot.
        """
        legal, state = self.battle.choices(1, self.kind1), self.battle.state
        return [c for c in legal if c & 3 != MOVE or c < 4 or state[111 + 2 * (c >> 2)] & 63 > 1] or legal

    def nybble(self):
        """Our choice, as a real Game Boy on our side would send it."""
        side = self.battle.state[88:176]
        kind, n = self.ours & 3, self.ours >> 2
        if kind == PASS:
            return 4 + side[80] - 1
        if kind == SWITCH:
            return 4 + side[80 + n - 1] - 1
        if n:
            return n - 1
        # No move to choose: asleep, trapped, locked into a move, or out of PP.
        status1, status2 = side[16], side[17]
        asleep = side[32 + 8 * (side[80] - 1) + 6] & 0x27
        foe_traps = self.battle.state[16] & 0x20
        locked = status1 & 0x33 or status2 & 0x18 or asleep     # Bide, Thrash, charging, trapping, recharge, Rage
        if not locked:
            return NO_ACTION if foe_traps else STRUGGLE
        last = side[86]                         # the game repeats the choice it made last
        if last == STRUGGLE_MOVE:
            return STRUGGLE
        if last == SKIP_MOVE:
            return NO_ACTION
        index = self.battle.state[181] & 15
        return index - 1 if index else 0

    def decode(self, player, n):
        """The engine's version of a choice from the cable."""
        kind = (self.kind0, self.kind1)[player]
        if kind == PASS:
            return 0
        legal = self.battle.choices(player, kind)
        if 4 <= n < 10:
            order = self.battle.order(player)
            c = SWITCH | (order.find(bytes([n - 3])) + 1) << 2
        else:
            c = MOVE | (n + 1 if n < 4 else 0) << 2
            if c not in legal:
                c = MOVE
        if c not in legal:
            raise ValueError("%s chose %X, but the engine only allows %s" % (("the game", "we")[player], n, legal))
        return c

    def swapped(self, theirs, ours):
        """Both sides have each other's choice."""
        if self.ran:
            return
        if self.over:
            raise ValueError("the game sent a choice after the engine ended the battle")
        if RUN in (theirs, ours):
            self.ran = 1 if theirs == RUN else 2
            return
        self.swaps -= 1
        if self.swaps == 0:
            pair = self.decode(0, theirs), self.decode(1, ours)
            self.log.append(pair)
            self._next(self.battle.update(*pair))


class Opponent:
    """Plays the battles that come in through `trade`, a gen1_battle.Battle, with the team loaded there.

    The AI plays the battle on from where it is, `think` times with its own dice, and picks what wins most often.
    Fewer times make a weaker opponent. It starts as soon as it knows the last turn, so it is often done before
    the player has chosen.
    """

    def __init__(self, trade, engine, think=3000):
        self.trade, self.engine, self.think = trade, engine, think
        self.search = bytearray(engine.call(0))         # 134 KB, so get it while memory is still in one piece
        self.number = 0                         # which battle this is, and how many swaps the engine has seen
        self.duel = None
        self.swaps = 0
        self.player = None                      # how many Pokemon the player brought last time, and the highest level
        self.raw = self.team = b""              # what the Game Boy sent before this battle, and our team in it

    def work(self):
        """Do the next small piece of work, a few ms at most. Returns False if there is nothing to do."""
        trade = self.trade
        if trade.state != BATTLE:
            return False
        try:
            return self._work(trade)
        except Exception as e:                  # out of step with the game: leave, so the player is not stuck
            self.duel = None
            trade.run()
            trade.message = "ran from the battle: %s" % e
            return False

    def _work(self, trade):
        if trade.battles != self.number:
            self.number, self.swaps, self.duel = trade.battles, 0, None
            self.raw, self.team = bytes(trade.rx[:trade.count]), trade.team
            rng, theirs = split(self.raw)
            party = party_of(theirs)
            self.duel = Duel(self.engine, rng, party, party_of(trade.team))
            self.player = min(6, len(party)), max(2, min(100, max([mon[33] for mon in party])))
            self.left = None
            return True
        duel = self.duel
        if duel is None:                        # something went wrong earlier in this battle
            return False
        if self.swaps < len(trade.log):
            pair = trade.log[self.swaps]
            self.swaps += 1
            duel.swapped(pair >> 4, pair & 15)
            self.left = None
            return True
        if duel.over:
            if duel.ran != 2:                   # after we run, wait for the game to leave
                trade.over()
            return False
        if self.left == 0:
            return False                        # our answer is with the trade code already
        if duel.ours is None:
            if self.left is None:
                legal = duel.legal()
                if len(legal) == 1:
                    duel.ours = legal[0]
                else:
                    self.start(legal)
            else:
                self.go_on()
            return True
        trade.choose(self.swaps, duel.nybble())
        self.left = 0
        return True

    def start(self, legal):
        """Begin to think about the next choice."""
        b = self.duel.battle
        self.engine.call(3, self.search, b.state, b.teams, self.duel.kind0 | self.duel.kind1 << 2 | 1 << 4, bytearray(legal), len(legal), getrandbits(30))
        self.left = self.think

    def go_on(self):
        n = min(self.left, 4)                   # 4 battles take about 3 ms on the Pico
        best = self.engine.call(4, self.search, n)
        self.left -= n
        if self.left == 0:
            self.duel.ours = best
            self.left = -1
