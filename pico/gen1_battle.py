"""Pokemon Gen 1 link battles (the Colosseum), on top of the Trade Center code.

Each turn both sides swap one number, their choice, and then work out the turn for themselves. This file
only does the swapping. gen1_duel.py follows the battle and decides what to answer.

Plain Python with no hardware in it, so it runs on the Pico and on the Mac.
"""
from gen1_trade import Trade, pack, ROOM, RANDOM, PARTY, PATCH, PREAMBLE

BATTLE = 7
RUN = 0xF                   # a choice: leave the battle
RX_LEN = 700                # random numbers + party + patch list, about 645 bytes


class Battle(Trade):
    """Does trades and battles. The two have separate Pokemon: load() for trades, load_team() for battles."""

    def __init__(self):
        self.trade_tx = self.team_tx = self.team = self.offer = None
        self.colosseum = None               # which room the player picked, None before that
        self.rx = bytearray(RX_LEN)         # what the Game Boy sent when it sat down
        self.count = 0
        self.battles = 0
        self.log = bytearray()              # one byte per swap: the player's choice * 16 + ours
        super().__init__()

    def load(self, block):
        super().load(block)
        self.offer, self.trade_tx = bytes(block), (self.tx_party, self.tx_patch)

    def load_team(self, block):
        """Set our team for battles: 11-byte trainer name + 404-byte party block with 1 to 6 Pokemon."""
        tx = pack(block)
        if self.busy or self.state == BATTLE and not self.fled:
            if tx != self.team_tx:
                raise ValueError("a battle with another team is going on")
            return
        self.team, self.team_tx = bytes(block), tx
        if self.trade_tx is None:
            self.tx_party, self.tx_patch = tx
        self.loaded = True

    def reset(self):
        super().reset()
        self.choice = None                  # our answer for this swap, once it is decided
        self.held = None                    # the player's choice, while the Game Boy is sending it
        self.fled = False                   # we are running from the battle
        self.prev = -1

    @property
    def waiting(self):
        """True while the player is waiting for our choice."""
        return self.state == BATTLE and self.held is not None and self.choice is None

    def choose(self, swap, choice):
        """Our choice for swap number `swap`, counted from 0. Saying it twice does no harm."""
        if self.state != BATTLE or swap != len(self.log):
            raise ValueError("not at swap %d" % swap)
        if choice == RUN:
            self.run()
        else:
            self.choice = choice

    def run(self):
        """Leave the battle. The game ignores this while it asks for a new Pokemon, so keep saying it."""
        self.choice = RUN
        self.fled = True
        self.message = "ran from the battle"

    def over(self):
        """The battle has ended, so the player walks around the Colosseum again."""
        if self.state == BATTLE:
            self.reset()
            self.message = "battle over"

    def on_byte(self, b):
        state = self.state
        if RANDOM <= state <= PATCH:        # about 340 us for these: keep the byte, answer, nothing else
            i = self.count
            if i < RX_LEN:
                self.rx[i] = b
                self.count = i + 1
            if state == PARTY:
                return self._party(b)
            if state == RANDOM:
                return self._random(b)
            reply = self._patch(b)
            if self.state != PATCH and self.colosseum:
                self.state = self.next = BATTLE
                self.battles += 1
                self.log = bytearray()
                self.held = self.choice = None
                self.fled = False
                self.message = "battle started"
            return reply
        if state == BATTLE:
            if b != self.prev or b != 0x01 and b != PREAMBLE:
                return self._battle(b)
            if b == PREAMBLE:               # a new battle. 0x01 would be a restarted Game Boy
                self.tx_party, self.tx_patch = self.team_tx
        if b == 0x01:
            self.colosseum = None
        elif state == ROOM and self.loaded:
            if b == 0xD4 or b == 0xD5:      # the player picked a room
                self.colosseum = b == 0xD5
                super().on_byte(b)
                if self.colosseum:
                    self.message = "entering the Colosseum"
                return 0xD0
            if b & 0xF0 == 0x60 and self.colosseum is not None:     # the player sat down
                tx = self.team_tx if self.colosseum else self.trade_tx
                if tx is None:              # not answering makes the Game Boy wait
                    self.message = ("no team is loaded to battle with" if self.colosseum
                                    else "no Pokemon is loaded to trade")
                    return 0x00
                self.tx_party, self.tx_patch = tx
        reply = super().on_byte(b)
        if self.state == RANDOM:
            self.count = 0
        return reply

    def _battle(self, b):
        # Every step comes at least ten times, so act only on the same byte twice in a row. A glitch on
        # the wire then cannot change a choice or skip a turn.
        same = b == self.prev
        self.prev = b
        if b & 0xF0 == 0x60:
            if same:
                self.held = b & 15
            return 0x00 if self.choice is None else 0x60 | self.choice
        if b == 0x00 and same and self.held is not None and self.choice is not None:
            self.log.append(self.held << 4 | self.choice)
            self.held = None
            self.choice = RUN if self.fled else None
        return 0x00
