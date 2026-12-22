"""Give the Pico a team, then watch and save the battles it plays against your Game Boy.

    python3 battle/play.py

Change TEAM below to give it other Pokemon. The Pico remembers its team and plays by itself, so this program
is only needed to change the team and to watch. Stop it with Ctrl-C at any time, even during a battle.
"""
import datetime, json, pathlib, sys, time

HERE = pathlib.Path(__file__).parent
PROJ = HERE.parent
sys.path[:0] = [str(HERE), str(PROJ)]
import pico_link
import trade_builder as tb
from battle_link import Match
from gen1_duel import MOVE, SWITCH, WIN, LOSE, TIE, check_team
from gen1_trade import NAME_LEN, MONS

NAME = 'PICO'                                   # who you battle, at most 10 letters
TEAM = [                                        # up to 6: Pokemon, level, 1 to 4 moves
    ('Squirtle', 5, ['Tackle', 'Tail_Whip']),
    ('Pidgey', 5, ['Gust', 'Sand_Attack']),
]
LOGS = HERE / 'logs'                            # every battle is saved here

table = lambda name: json.load(open(PROJ / name, encoding='utf-8'))
MOVES, BYTES = table('moves_with_pp.json'), {c: int(b) for b, c in table('char_byte.json').items()}
MOVE_NAMES = {m['id']: name.replace('_', ' ').upper() for name, m in MOVES.items()}
LETTERS = {b: c for c, b in BYTES.items()}


def build_team(team=TEAM, name=NAME):
    """11-byte trainer name + 404-byte party block."""
    base, ids, types = table('species_to_cr_type_growth_base_stats.json'), table('species.json'), table('type.json')
    typed = {s: [rate, types[a], types[b], growth, stats] for s, (rate, a, b, growth, stats) in base.items()}
    if not 1 <= len(team) <= 6:
        raise ValueError('a team has 1 to 6 Pokemon')
    trainer = bytes(tb.get_TRAINER_name(name, BYTES))
    species, mons, nicks = b'', b'', b''
    for who, level, moves in team:
        moves = (moves + [''] * 4)[:4]
        mons += bytes(tb.generate_mon_block(base, ids, typed, MOVES, who, *moves, 1, *[0] * 5, *[8] * 4, level))
        species += bytes([ids[who]])
        nicks += bytes(tb.get_mon_nickname(who, BYTES))
    n = len(team)
    return (trainer + bytes([n]) + (species + b'\xFF').ljust(7, b'\0') + mons.ljust(6 * 44, b'\0')
            + (trainer * n).ljust(66, b'\x50') + nicks.ljust(66, b'\x50'))


def text(raw):
    return ''.join(LETTERS.get(b, '?') for b in raw.split(b'\x50')[0])


def nickname(block, i):
    start = MONS + 6 * 44 + 6 * NAME_LEN + i * NAME_LEN
    return text(block[start:start + NAME_LEN])


def fighter(match, player):
    """(nickname, level, HP, full HP, status) of the Pokemon that is out."""
    b = match.duel.battle; raw, teams = b.raw(), bytes(b.teams)
    i = b.order(player)[0] - 1
    m, s = 88 * player + 32 + 8 * i, 108 * player + 18 * i
    st = raw[m + 6]
    status = ('asleep' if st & 7 else 'poisoned' if st & 8 else 'burned' if st & 16 else 'frozen' if st & 32
              else 'paralyzed' if st & 64 else '')
    return (nickname((match.theirs, match.block)[player], i), teams[s + 16], raw[m] | raw[m + 1] << 8,
            teams[s] | teams[s + 1] << 8, status)


def show(match):
    """Both Pokemon, to check against the Game Boy: your HP is a number there, the AI's only a bar."""
    for player, who in enumerate(('You', NAME)):
        name, level, hp, full, status = fighter(match, player)
        bar = hp * 48 // full if hp * 48 >= full else min(hp, 1)        # the game's own bar is 48 dots long
        print('  %-10s %-10s L%-3d %3d/%-3d [%s] %s' % (who, name, level, hp, full, ('#' * -(-bar // 2)).ljust(24, '.'), status))


def describe(match, player, choice, before):
    kind, n = choice & 3, choice >> 2
    block = (match.theirs, match.block)[player]
    if kind == SWITCH:
        return 'sends out ' + nickname(block, before['order'][player][n - 1] - 1)
    if kind == MOVE:
        return 'chooses ' + MOVE_NAMES[before['moves'][player][n - 1]] if n else 'has no choice this turn'
    return None


def snapshot(battle):
    raw = battle.raw()
    return dict(order=[battle.order(0), battle.order(1)], moves=[raw[24:32:2], raw[112:120:2]])


def result(duel):
    if duel.ran:
        return 'you ran' if duel.ran == 1 else NAME + ' ran'
    # When both teams faint together, the game tells both players YOU LOSE.
    return {WIN: 'you win', LOSE: 'you lose', TIE: 'both teams fainted'}.get(duel.result, 'unfinished')


def save(match, path):
    """Enough to replay the battle exactly."""
    LOGS.mkdir(exist_ok=True)
    path.write_text(json.dumps(dict(result=result(match.duel), random=match.rng.hex(), player=match.theirs.hex(),
                                    ai=match.block.hex(), swaps=match.raw_log.hex()), indent=1))


def play(match, wait=lambda: time.sleep(0.05)):
    """Follow battles until stopped."""
    number = seen = before = path = None
    done = False
    while True:
        wait()
        if not match.poll():
            continue
        duel = match.duel
        if duel is None:
            continue
        if match.number != number:
            number, seen, done = match.number, 0, False
            path = LOGS / datetime.datetime.now().strftime('%Y-%m-%d_%H.%M.%S.json')
            print('\n=== Battle against %s ===' % text(match.theirs[:NAME_LEN]))
            if duel.log:
                print('  (carrying on after %d turns)' % len(duel.log))
                seen = len(duel.log)
            before = snapshot(duel.battle); show(match)
        save(match, path)
        if done:
            continue
        if len(duel.log) > seen:
            seen = len(duel.log)
            for player, who in enumerate(('You', NAME)):
                what = describe(match, player, duel.log[-1][player], before)
                if what: print('  %s: %s' % (who, what))
            print('--- after choice %d' % seen); show(match)
            before = snapshot(duel.battle)
        if duel.over:
            done = True
            print('=== %s ===\nSaved as %s. Sit down again for another battle.' % (result(duel).capitalize(), path))


def main():
    block = build_team()
    check_team(block)
    while True:
        try:
            with pico_link.Pico() as pico:
                try:
                    pico.ask('TEAM ' + block.hex())
                    print('The Pico is ready with', ', '.join('%s (level %d)' % (t[0], t[1]) for t in TEAM))
                except ValueError as e:         # a battle with another team is going on
                    print('Kept the old team: %s. Start this again after the battle to change it.' % e)
                print('Talk to the Cable Club attendant, choose COLOSSEUM, and sit down at the table.')
                match = Match(pico.ask)
                while True:
                    try:
                        play(match)
                    except ValueError as e:     # nothing to show for this battle. The Pico plays on
                        print('Cannot follow this battle: %s' % e)
        except ConnectionError as e:
            print('Problem: %s. Trying again...' % e)
            time.sleep(3)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nStopped.')
