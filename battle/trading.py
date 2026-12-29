"""What the web page needs for trades: making the Pokemon that the Pico offers, and reading who was traded for whom.

The Pico offers one Pokemon, again and again, until it gets another. Any Pokemon with any moves is allowed. read() says
what the games could not give.
"""
import random

import lab
import legal
import pico_link
import trade_builder as tb
from gen1_duel import party_of, split
from gen1_trade import MONS, NAME_LEN, check_block

DVS = {'max': [15] * 4, 'shiny': [15, 10, 10, 10]}      # attack, defense, speed, special. HP follows from these
TRAINING = {'none': 0, 'light': 5000, 'medium': 25000, 'heavy': 50000, 'full': 65535}      # stat experience for each stat
MOVES = sorted(name for name, m in lab.MOVES.items() if m['id'])
BY_ID = {lab.MOVES[name]['id']: name for name in MOVES}
FIRST = dict(pokemon='Haunter', level=40, moves=['Hypnosis', 'Dream_Eater', 'Night_Shade', 'Confuse_Ray'],
             trainer=lab.NAME, number=None, dvs='random', training='none')      # what the page suggests. number: a random one

whole = lambda n, low, high: type(n) is int and low <= n <= high


def build(pokemon, level, moves, trainer, number, dvs, training):
    """11-byte trainer name + 404-byte trade block, as mon_trade_UI.py makes it. A ValueError if the game has no such thing."""
    if pokemon not in lab.BASE:
        raise ValueError('there is no such Pokemon')
    if not whole(level, 2, 100):
        raise ValueError('the level goes from 2 to 100')
    if not isinstance(moves, list) or not 1 <= len(moves) <= 4 or not set(moves) <= set(MOVES) or len(set(moves)) < len(moves):
        raise ValueError('it needs 1 to 4 different moves')
    if not isinstance(trainer, str) or not 1 <= len(trainer) <= 10 or not set(trainer) <= set(lab.BYTES):
        raise ValueError('the trainer\'s name has 1 to 10 letters that the game knows')
    if not whole(number, 0, 65535):
        raise ValueError('the trainer\'s ID number goes from 0 to 65535')
    if training not in TRAINING:
        raise ValueError('there is no such training')
    dvs = [random.randint(0, 15) for _ in range(4)] if dvs == 'random' else DVS.get(dvs, dvs) if isinstance(dvs, str) else dvs
    if not isinstance(dvs, list) or len(dvs) != 4 or not all(whole(dv, 0, 15) for dv in dvs):
        raise ValueError('the DVs are four numbers from 0 to 15')
    name = tb.get_TRAINER_name(trainer, lab.BYTES)
    mon = tb.generate_mon_block(lab.BASE, lab.IDS, lab.TYPED, lab.MOVES, pokemon, *(moves + [''] * 4)[:4], number,
                                *[TRAINING[training]] * 5, *dvs, level)
    block = bytes(name) + bytes(tb.generate_trade_block(pokemon, lab.IDS, mon, name, tb.get_mon_nickname(pokemon, lab.BYTES)))
    check_block(block)
    return block


def read(block):
    """What build() was asked for, and what came of it: the stats, and what the games could not give."""
    mon = party_of(block)[0]
    word = lambda i: mon[i] << 8 | mon[i + 1]
    pokemon, level, moves = lab.BY_NUMBER.get(mon[0], '?'), mon[33], [BY_ID[m] for m in mon[8:12] if m in BY_ID]
    return dict(pokemon=pokemon, level=level, moves=moves, trainer=lab.text(block[MONS + 6 * 44:][:NAME_LEN]), number=word(12),
                dvs=[mon[27] >> 4, mon[27] & 15, mon[28] >> 4, mon[28] & 15],
                training=next((name for name, exp in TRAINING.items() if exp == word(17)), 'none'),
                stats=[word(i) for i in (34, 36, 38, 40, 42)], impossible=(legal.problem(pokemon, level, moves) or '').replace('_', ' '))


def offered(ask):
    """The Pokemon that the Pico offers, as read() shows it. None if there is none."""
    try:
        block = bytes.fromhex(ask('OFFER'))
    except ValueError:                          # an older program on the Pico cannot say it. Take the last one from here
        block = pico_link.OFFER.read_bytes() if pico_link.OFFER.exists() else b''
    try:
        check_block(block)
        return read(block)
    except (OSError, ValueError):
        return None


def moves(pokemon, level):
    """(all it can know at this level in Red, Blue and Yellow, up to four that suit it)"""
    if pokemon not in legal.DATA or not 2 <= level <= 100:
        raise ValueError('there is no such Pokemon')
    level = max(level, legal.lowest(pokemon))
    return [m for m in MOVES if legal.can_know(pokemon, level, [m])], legal.fit(pokemon, level, among=MOVES)


class Party:
    """The player's Pokemon, from what the Game Boy sent when it sat down."""

    def __init__(self, raw):
        self.block = split(raw)[1]
        self.mons = [(mon, lab.nickname(self.block, i)) for i, mon in enumerate(party_of(self.block))]

    def names(self):
        """[nickname, level] of each"""
        return [[name, mon[33]] for mon, name in self.mons]

    def trade(self, after):
        """What a trade has changed, from the party after it: ([nickname, level] given, [nickname, level] got).
        What you get is always the last one, evolved if it does. None if this is not the same party with one trade."""
        for i in range(len(self.mons)):
            if self.mons[:i] + self.mons[i + 1:] == after.mons[:-1]:
                return self.names()[i], after.names()[-1]
