"""Pokemon Gen 1 trade protocol, from the link partner's side.

The Game Boy runs the clock. Each byte it sends also clocks one byte out of us, so the
reply returned by on_byte() goes out during the *next* byte.

Plain Python with no hardware in it, so it runs on the Pico and on the Mac.
"""

NAME_LEN = 11
MONS = NAME_LEN + 8         # trainer name, party count, 6 species + end marker, then the Pokemon
MONS_LEN = 6 * 44
BLOCK_LEN = 415             # trainer name + the 404 bytes trade_builder makes

PREAMBLE = 0xFD             # sent before each data block so both sides can line up
NO_DATA = 0xFE              # means "nothing to send", so it can never be sent as data
LIST_END = 0xFF
PATCH_SPLIT = 252           # patch positions are one byte, so the list comes in two parts
PATCH_LEN = 200

ROOM, RANDOM, PARTY, PATCH, SELECT, CONFIRM, FINISH = range(7)


def make_patch(block):
    """Replace NO_DATA bytes in the Pokemon data with 0xFF and list where they were."""
    block = bytearray(block)
    patch = bytearray()
    for i in range(MONS_LEN):
        if i == PATCH_SPLIT:
            patch.append(LIST_END)
        if block[MONS + i] == NO_DATA:
            block[MONS + i] = 0xFF
            patch.append(i % PATCH_SPLIT + 1)
    patch.append(LIST_END)
    return bytes(block), bytes(patch)


def check_block(block):
    """Raise ValueError if the Game Boy could not receive this block safely."""
    if len(block) != BLOCK_LEN:
        raise ValueError("expected %d bytes, got %d (is a name too long?)" % (BLOCK_LEN, len(block)))
    count = block[NAME_LEN]
    if not 1 <= count <= 6 or block[NAME_LEN + 1 + count] != LIST_END:
        raise ValueError("party count and species list do not match")
    names = MONS + MONS_LEN
    for start in [0] + [names + NAME_LEN * i for i in range(12)]:
        name = block[start:start + NAME_LEN]
        if 0x50 not in name:
            raise ValueError("names can have 10 characters at most")
        if NO_DATA in name:
            raise ValueError("names cannot contain an 8: the link cable uses that byte for 'no data'")


def pack(block):
    """Everything we send for one party: the party block and its patch list, with their preambles."""
    check_block(block)
    data, patch = make_patch(block)
    if len(patch) > PATCH_LEN - 10:
        raise ValueError("too many 0xFE bytes to patch")
    return (bytes([PREAMBLE] * 7) + data + bytes(64),
            bytes([PREAMBLE] * 4) + bytes(7) + patch + bytes(PATCH_LEN - 10 - len(patch)))


class Trade:
    def __init__(self):
        self.loaded = False
        self.trades = 0
        self.message = "waiting for the Game Boy"
        self.reset()

    def reset(self):
        self.state = self.next = ROOM
        self.n = 0                  # position in the block the Game Boy is sending
        self.i = 0                  # position in the block we are sending

    def load(self, block):
        """Set what we offer: 11-byte trainer name + 404-byte trade block.

        The Game Boy sees it the next time it swaps parties.
        """
        if self.busy:
            raise ValueError("a trade is being set up right now, try again in a moment")
        self.tx_party, self.tx_patch = pack(block)
        self.loaded = True

    @property
    def first(self):
        """Reply to have queued before the Game Boy says anything. 2 = "you run the clock"."""
        return 0x02 if self.loaded else 0x00

    @property
    def busy(self):
        """True while a data block is moving, when every byte has to be answered quickly."""
        return RANDOM <= self.state <= PATCH

    def on_byte(self, b):
        state = self.state
        if state == PARTY:
            return self._party(b)
        if state == PATCH:
            return self._patch(b)
        if state == RANDOM:
            return self._random(b)

        # The rest is handshaking, about one byte per video frame.
        if b == 0x01:                       # Cable Club attendant looking for a partner
            self.message = "Game Boy found" if self.loaded else "Game Boy found, but no Pokemon is loaded"
            self.reset()
            return self.first
        if not self.loaded:
            return 0x00
        if b == 0x00:                       # zeros follow every agreed choice
            if self.next != state:
                self._enter(self.next)
            return 0x00
        if b & 0xF0 == 0x60:
            return self._choice(b)
        if b & 0xF0 == 0xD0:                # Trade Center / Colosseum / Cancel menu
            if b & 0x08 or b == 0xD6:
                self.message = "link cancelled on the Game Boy"
            elif b == 0xD5:
                self.message = "Colosseum chosen, but only the Trade Center works"
            elif b == 0xD4:
                self.message = "entering the Trade Center"
            return 0xD0
        if b == PREAMBLE:
            self.state = self.next = RANDOM
            self.n = 0
            return PREAMBLE
        return 0x00

    def _choice(self, b):
        """Answer a 0x6n byte. The Game Boy repeats it until we answer with one of our own."""
        if self.state == SELECT:
            if b == 0x6F:                   # Cancel
                self.next = ROOM
                return 0x6F
            self.next = CONFIRM
            return 0x60                     # always offer our first Pokemon
        if self.state == CONFIRM:           # 0x62 = trade, 0x61 = cancel
            self.next = FINISH if b == 0x62 else SELECT
            return b
        if self.state == FINISH:
            self.next = ROOM
        return 0x60

    def _enter(self, state):
        old, self.state = self.state, state
        if state == CONFIRM:
            self.message = "Pokemon chosen, confirm the trade"
        elif state == FINISH:
            self.message = "trading"
        elif old == CONFIRM:
            self.message = "trade declined on the Game Boy"
        elif old == FINISH:
            self.trades += 1
            self.message = "trade complete"
        elif old == SELECT:
            self.message = "left the trade menu"

    def _random(self, b):
        # Random numbers for link battles. The Game Boy running the clock uses its own, so ours are ignored.
        if b != PREAMBLE:
            self.n = 1
            return 0x00
        if self.n:                          # second preamble: its party comes next
            self.state = self.next = PARTY
            self.n = self.i = 0
        return PREAMBLE

    def _party(self, b):
        n = self.n
        if n or b != PREAMBLE:
            if b == PREAMBLE and n >= BLOCK_LEN + 3:    # 3 spare bytes follow the party
                self.state = self.next = PATCH
                self.n = 1
                return PREAMBLE
            self.n = n + 1
        self.i = i = self.i + 1
        return self.tx_party[i] if i < len(self.tx_party) else 0x00

    def _patch(self, b):
        n = self.n
        if n <= PATCH_LEN:
            self.n = n + 1
            return self.tx_patch[n]
        self.state = self.next = SELECT
        self.message = "parties swapped, choose a Pokemon on the Game Boy"
        return 0x00

    def abort(self):
        """Call when the Game Boy goes quiet in the middle of a data block."""
        self.message = "the Game Boy stopped in the middle of a transfer"
        self.reset()
