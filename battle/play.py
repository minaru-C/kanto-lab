"""Give the Pico a team, then watch, save and look back at the battles it plays against your Game Boy.

    python3 battle/play.py                    your own team, TEAM below
    python3 battle/play.py brock              a trainer from the game (python3 battle/play.py list shows them all)
    python3 battle/play.py brock --level 10   the same, with the strongest Pokemon at level 10
    python3 battle/play.py brock --skill hard easy, normal, hard or expert
    python3 battle/play.py brock --stats max  better Pokemon: trainer, wild, trained or max
    python3 battle/play.py random             a new random team for every battle (--size 3: with 3 Pokemon)
    python3 battle/play.py random --difficulty hard     easy, normal, hard, expert or champion: better teams and a
                                              smarter AI. Or choose them yourself with --team and --skill
    python3 battle/play.py gauntlet           every gym leader, the Elite Four and the champion, one after the other. The
                                              Pico remembers how far you are (--restart: from Brock again)
    python3 battle/play.py review             look back at the last battle, or at the file you name

    python3 battle/play.py random --difficulty hard --store     1,000 teams on the Pico, so it brings a new one to every
                                              battle without this computer. Add --latest for this month's statistics
    python3 battle/play.py stored             back to those teams after you played somebody else

The Pico remembers its team and plays by itself, so this program is only needed to change the opponent and to
watch. Stop it with Ctrl-C at any time, even during a battle.
"""
import argparse, datetime, json, pathlib, sys, time

HERE = pathlib.Path(__file__).parent
PROJ = HERE.parent
sys.path[:0] = [str(HERE), str(PROJ)]
import pico_link
import trade_builder as tb
from battle_link import Engine, Match           # this one also finds the folder with the Pico's code
import legal
import make_usage
import team_store
from opponents import DIFFICULTIES, GAUNTLET, SKILLS, STATS, TEAMS, TRAINERS, lowest_level, quality, scaled
from review import MISTAKE, review
from strong_teams import new_team
from gen1_duel import MOVE, SWITCH, WIN, LOSE, TIE, check_team, party_of
from gen1_trade import NAME_LEN, MONS

NAME = 'PICO'                                   # your own opponent's name, at most 10 letters
TEAM = [                                        # its team, up to 6: Pokemon, level, 1 to 4 moves
    ('Squirtle', 5, ['Tackle', 'Tail_Whip']),
    ('Pidgey', 5, ['Gust', 'Sand_Attack']),
]
LOGS = HERE / 'logs'                            # every battle is saved here

table = lambda name: json.load(open(PROJ / name, encoding='utf-8'))
MOVES, BYTES = table('moves_with_pp.json'), {c: int(b) for b, c in table('char_byte.json').items()}
MOVE_NAMES = {m['id']: name.replace('_', ' ').upper() for name, m in MOVES.items()}
LETTERS = {b: c for c, b in BYTES.items()}
BY_NUMBER = {i: name for name, i in table('species.json').items()}


def build_team(team=TEAM, name=NAME, stats='trainer'):
    """11-byte trainer name + 404-byte party block. A ValueError if one of the Pokemon is impossible."""
    base, ids, types = table('species_to_cr_type_growth_base_stats.json'), table('species.json'), table('type.json')
    typed = {s: [rate, types[a], types[b], growth, stats] for s, (rate, a, b, growth, stats) in base.items()}
    if not 1 <= len(team) <= 6:
        raise ValueError('a team has 1 to 6 Pokemon')
    trainer = bytes(tb.get_TRAINER_name(name, BYTES))
    species, mons, nicks = b'', b'', b''
    for who, level, moves in team:
        wrong = legal.problem(who, level, moves)
        if wrong:
            raise ValueError(wrong)
        moves = (moves + [''] * 4)[:4]
        stat_exp, dvs = quality(stats, who, level, typed[who][3])
        mons += bytes(tb.generate_mon_block(base, ids, typed, MOVES, who, *moves, 1, *stat_exp, *dvs, level))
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


def impossible(block):
    """What Gen 1 games alone cannot give in this party."""
    known = {m['id']: name for name, m in MOVES.items()}
    for mon in party_of(block):
        yield legal.problem(BY_NUMBER.get(mon[0], 'MissingNo.'), mon[33], [known.get(m, '?') for m in mon[8:12] if m])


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


def names(match):
    return 'You', text(match.block[:NAME_LEN])


def show(match):
    """Both Pokemon, to check against the Game Boy: your HP is a number there, the AI's only a bar."""
    for player, who in enumerate(names(match)):
        name, level, hp, full, status = fighter(match, player)
        bar = hp * 48 // full if hp * 48 >= full else min(hp, 1)        # the game's own bar is 48 dots long
        print('  %-10s %-10s L%-3d %3d/%-3d [%s] %s' % (who, name, level, hp, full, ('#' * -(-bar // 2)).ljust(24, '.'), status))


def option(blocks, player, choice, raw):
    """What a choice is called. raw: the engine's state when it was made. None if there was nothing to choose."""
    kind, n = choice & 3, choice >> 2
    side = raw[88 * player:]
    if kind == SWITCH:
        return nickname(blocks[player], side[80 + n - 1] - 1)
    return MOVE_NAMES[side[24 + 2 * (n - 1)]] if kind == MOVE and n else None


def describe(blocks, player, choice, raw):
    name = option(blocks, player, choice, raw)
    if name:
        return ('sends out ' if choice & 3 == SWITCH else 'chooses ') + name
    return 'has no choice this turn' if choice & 3 == MOVE else None


def result(duel):
    if duel.ran:
        return 'you ran' if duel.ran == 1 else 'the AI ran'
    # When both teams faint together, the game tells both players YOU LOSE.
    return {WIN: 'you win', LOSE: 'you lose', TIE: 'both teams fainted'}.get(duel.result, 'unfinished')


def look_back(engine, rng, theirs, ours, swaps):
    """Print how likely you were to win before each choice, and where another one was better."""
    blocks = theirs, ours
    duel, moments = review(engine, rng, theirs, ours, swaps)
    choices = [m for m in moments if len(m.chances) > 1]
    if not choices:
        return
    print('\nYour chance to win before each choice, as the AI sees it:')
    for m in choices:
        name = lambda c: ('send out ' if c & 3 == SWITCH else '') + (option(blocks, 0, c, m.raw) or 'nothing')
        print('  %3d  %3.0f%% [%s] %s' % (m.number, m.before, ('#' * round(m.before / 5)).ljust(20, '.'),
                                          'you ran' if m.chosen is None else name(m.chosen))
              + (', but %s was better: this left you %.0f%%' % (name(m.best), m.chances[m.chosen]) if m.mistake else ''))
    mistakes = [m for m in choices if m.mistake]
    if duel.ran == 1:
        print('You ran when you had a %.0f%% chance to win.' % moments[-1].before)
    if mistakes:
        worst = max(mistakes, key=lambda m: m.lost)
        print('Choices that cost you %d points or more: %d of %d. The most expensive was number %d (%.0f points).'
              % (MISTAKE, len(mistakes), len(choices), worst.number, worst.lost))
    elif not duel.ran:
        print('No choice cost you %d points or more. Well played!' % MISTAKE)
    if duel.result in (WIN, LOSE):
        luck = (100 if duel.result == WIN else 0) - moments[0].before + sum(m.lost for m in mistakes)
        print('Luck and %s\'s choices were worth %.0f points %s you.' % (text(ours[:NAME_LEN]), abs(luck), 'for' if luck >= 0 else 'against'))


def save(match, path):
    """Enough to replay the battle exactly."""
    LOGS.mkdir(exist_ok=True)
    path.write_text(json.dumps(dict(result=result(match.duel), random=match.rng.hex(), player=match.theirs.hex(),
                                    ai=match.block.hex(), swaps=match.raw_log.hex()), indent=1))


def play(match, wait=lambda: time.sleep(0.05), ended=lambda: None):
    """Follow battles until stopped. Calls ended() after each one."""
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
            for wrong in filter(None, impossible(match.theirs)):
                print('  Your team is not possible with Gen 1 games alone: %s.' % wrong.replace('_', ' '))
            if duel.log:
                print('  (carrying on after %d turns)' % len(duel.log))
                seen = len(duel.log)
            before = duel.battle.raw(); show(match)
        save(match, path)
        if done:
            continue
        if len(duel.log) > seen:
            seen = len(duel.log)
            for player, who in enumerate(names(match)):
                what = describe((match.theirs, match.block), player, duel.log[-1][player], before)
                if what: print('  %s: %s' % (who, what))
            print('--- after choice %d' % seen); show(match)
            before = duel.battle.raw()
        if duel.over:
            done = True
            print('=== %s ===' % result(duel).capitalize())
            ended()
            look_back(match.engine, match.rng, match.theirs, match.block, match.raw_log)
            print('Saved as %s.\nSit down again for another battle.' % path)


def review_file(path):
    """Look back at a saved battle. path: None for the last one."""
    files = sorted(LOGS.glob('*.json'))
    if not path and not files:
        sys.exit('No battle is saved yet.')
    path = pathlib.Path(path or files[-1])
    try:
        saved = json.loads(path.read_text())
        rng, theirs, ours, swaps = (bytes.fromhex(saved[k]) for k in ('random', 'player', 'ai', 'swaps'))
    except (OSError, ValueError, KeyError, TypeError) as e:
        sys.exit('%s is not a saved battle: %s' % (path, e))
    print('%s, against %s: %s' % (path.stem, text(ours[:NAME_LEN]), saved['result']))
    look_back(Engine(), rng, theirs, ours, swaps)


def list_trainers():
    for name, (skill, team) in TRAINERS.items():
        print('%-11s %-7s %s' % (name, skill, ', '.join('%s %d' % mon[:2] for mon in team)))
    print('%-11s %-7s a new team for every battle' % ('random', 'expert'))
    print('\nFor random, --difficulty chooses a team and a skill:')
    for name, (kind, skill) in DIFFICULTIES.items():
        print('  %-9s --team %-7s --skill %s' % (name, kind, skill))
    for option, choices in (('team', TEAMS), ('stats', STATS)):
        print('\n--%s says how good the %s:' % (option, 'random team is' if option == 'team' else 'Pokemon themselves are'))
        for name, what in choices.items():
            print('  %-9s %s' % (name, what))


def opponent(args):
    """(name, function that makes the team for the next battle, skill, kind of random team) from the command line."""
    skill, team = TRAINERS.get(args.opponent, ('expert', TEAM))
    kind = 'mixed'
    if args.difficulty:
        kind, skill = DIFFICULTIES[args.difficulty]
    kind = args.team or kind
    engine = Engine() if kind == 'best' else None

    def next_team():
        if args.opponent == 'random':
            return new_team(kind, args.size or 6, args.level, engine, lambda team: party_of(build_team(team, stats=args.stats)))
        if args.level and args.level < lowest_level(team):
            raise ValueError('the lowest level for this team is %d' % lowest_level(team))
        return scaled(team, args.level) if args.level else team
    return (args.opponent or NAME).upper(), next_team, args.skill or skill, kind


def load(ask, name, team, skill, wait=lambda: time.sleep(0.05), stats='trainer', kind='mixed'):
    """Give the Pico its next opponent. Returns False if it is in a battle with another one."""
    block = build_team(team, name, stats)
    for _ in range(20):                         # right after a battle the Pico may need a moment
        try:
            ask('TEAM ' + block.hex())
            break
        except ValueError as e:
            problem = e
            wait()
    else:
        print('Kept the old opponent: %s.' % problem)
        return False
    ask('THINK %d' % SKILLS[skill])
    # What is in a random team is a surprise
    print('%s is ready (%s, %s stats) with %s' % (name, skill, stats, '%d Pokemon (%s team)' % (len(team), kind) if name == 'RANDOM' else
                                        ', '.join('%s (level %d)' % mon[:2] for mon in team)))
    return True


def one_by_one(name, next_team, skill, kind, stats):
    """Give the Pico a team before every battle. Returns what watch() needs."""
    try:
        check_team(build_team(next_team(), name, stats))
    except ValueError as e:
        sys.exit('The Pico cannot have this team: %s.' % e)
    loaded = None

    def change(ask, first):
        nonlocal loaded
        team = next_team()
        if first or team != loaded:
            loaded = team if load(ask, name, team, skill, stats=stats, kind=kind) else None
        return loaded is not None
    return change


def last_player():
    """(how many Pokemon you brought to the last saved battle, their highest level)"""
    for path in sorted(LOGS.glob('*.json'), reverse=True):
        try:
            party = party_of(bytes.fromhex(json.loads(path.read_text())['player']))
            return len(party), max(mon[33] for mon in party)
        except (OSError, ValueError, KeyError, IndexError):
            pass
    return 6, team_store.LEVEL


def stored(args):
    """Let the Pico bring its stored teams, new ones first with --store. Returns what watch() needs."""
    data, player = None, last_player()
    if args.store is not None:
        _, _, skill, kind = opponent(args)
        level = args.level or min(team_store.LEVEL, player[1])
        size = args.size if kind == 'best' and args.size else 6     # a smaller team is a part of these
        print('Making the teams...')
        teams = team_store.make_all(kind, size, level, args.stats, args.store or None)
        data = team_store.pack(teams, kind, args.stats, SKILLS[skill])

    def change(ask, first, wait=lambda: time.sleep(0.05)):
        nonlocal data
        if not first and data is None:
            print('The Pico has picked its next team.')
            return True
        for _ in range(20):                     # right after a battle the Pico may need a moment
            try:
                if data:
                    team_store.send(ask, data)
                    data = None
                count, think = ask('STOCK %d %d %d %d' % (args.size or 0, args.level or 0, *player)).split()
                break
            except ValueError as e:
                if str(e) != 'a battle is going on':
                    raise
                wait()
        else:
            return data is None
        ask('THINK %d' % (SKILLS[args.skill] if args.skill else int(think)))
        print('%s teams are stored on the Pico. It brings a new one to every battle, with or without this computer:\n%s, %s.' % (
            count, '%d Pokemon' % args.size if args.size else 'as many Pokemon as you did last time',
            'up to level %d' % args.level if args.level else 'up to your highest level then'))
        return True
    return change


def gauntlet(args, chosen):
    """Let the Pico bring the trainers of the gauntlet. chosen: use the settings in args, even if it has others already.
    Returns what watch() needs."""
    try:
        data = team_store.gauntlet(args.level, args.skill, args.stats)
    except ValueError as e:
        sys.exit('The Pico cannot have these teams: %s.' % e)
    go, place = 'NEW' if args.restart else 'GO', None

    def begin(ask):
        """Send the trainers if the Pico does not have them yet. The player stays where they were."""
        try:
            stored = ask('GAUNTLET').split()[-1]
        except ValueError as e:
            if str(e) != 'no gauntlet is stored':
                raise
            stored = None
        if stored is None or chosen and stored != '%08x' % int.from_bytes(data[4:8], 'little'):
            team_store.send(ask, data)
        ask('GAUNTLET ' + go)

    def change(ask, first, wait=lambda: time.sleep(0.05)):
        nonlocal go, place
        for _ in range(20):                     # right after a battle the Pico may need a moment
            try:
                if go:
                    begin(ask)
                    go = None
                on, at, count, lost, done, counted = [int(x) for x in ask('GAUNTLET').split()[:6]]
                if first or counted:
                    break
            except ValueError as e:
                if str(e) != 'a battle is going on':
                    raise
            wait()
        else:
            if go:
                return False
        if not on:
            print('Another program has ended the gauntlet. Start this one again to go on.')
            return True
        if place and not first:
            was, had, times = place
            who = GAUNTLET[was].upper()
            if done > times:
                print('You beat %s and finished the gauntlet, with %d battle%s lost on the way!' % (who, had, 's' * (had != 1)))
            elif at > was:
                print('You beat %s!' % who)
            elif lost == had:
                print('That battle does not count.')
            else:
                print('%s won. %s' % (who, 'Try again.' if at == was else 'As in the game, you start again at %s.' % GAUNTLET[at].upper()))
        place = at, lost, done
        party = party_of(bytes.fromhex(ask('OURS')))
        print('Gauntlet: [%s] %d of %d beaten, %d lost%s. Next is %s with %s.' % (
            ('#' * at).ljust(count, '.'), at, count, lost, ', finished %d time%s before' % (done, 's' * (done != 1)) if done else '',
            GAUNTLET[at].upper(), ', '.join('%s (level %d)' % (BY_NUMBER[mon[0]], mon[33]) for mon in party)))
        return True
    return change


def watch(change):
    """Show the battles. change(ask, first): called with each connection to the Pico and after every battle."""
    while True:
        try:
            with pico_link.Pico() as pico:
                try:
                    if not change(pico.ask, True):
                        print('It changes when this battle is over.')
                except ValueError as e:
                    if str(e) == 'unknown command':
                        sys.exit('The Pico has an older version of the program. Copy the new one to it, see README.md.')
                    if str(e) == 'no teams are stored':
                        sys.exit('No teams are stored on the Pico yet. Store some with: play.py random --store')
                    raise
                print('Talk to the Cable Club attendant, choose COLOSSEUM, and sit down at the table.')
                match = Match(pico.ask)
                while True:
                    try:
                        play(match, ended=lambda: change(pico.ask, False))
                    except ValueError as e:     # nothing to show for this battle. The Pico plays on
                        print('Cannot follow this battle: %s' % e)
        except ConnectionError as e:
            print('Problem: %s. Trying again...' % e)
            time.sleep(3)


def main():
    p = argparse.ArgumentParser(description='Choose who the Pico plays as, and watch its battles.')
    p.add_argument('opponent', nargs='?', type=str.lower, metavar='opponent',
                   choices=[*TRAINERS, 'random', 'stored', 'gauntlet', 'list', 'review'],
                   help='a trainer, or: random, stored, gauntlet, list, review. Nothing for your own team')
    p.add_argument('file', nargs='?', help='for review: a saved battle')
    p.add_argument('--level', type=int, metavar='2-100', help='for its strongest Pokemon')
    p.add_argument('--size', type=int, metavar='1-6', help='how many Pokemon a random team has')
    p.add_argument('--difficulty', choices=DIFFICULTIES, help='for random: how good its team is and how well it plays')
    p.add_argument('--team', choices=TEAMS, help='for random: only how good its team is, see: list')
    p.add_argument('--skill', choices=SKILLS, help='how far the AI thinks')
    p.add_argument('--stats', choices=STATS, help='how good its Pokemon are, see: list')
    p.add_argument('--store', type=int, nargs='?', const=0, metavar='HOW MANY',
                   help='for random: many teams on the Pico, so it does not need this computer (%d, or %d for champion)'
                   % (team_store.TEAMS, team_store.BEST))
    p.add_argument('--latest', action='store_true', help="for random: get this month's statistics for strong teams first")
    p.add_argument('--restart', action='store_true', help='for gauntlet: start from Brock again')
    args = p.parse_args()
    chosen = bool(args.level or args.skill or args.stats)
    args.stats = args.stats or 'trainer'
    if args.level is not None and not 2 <= args.level <= 100:
        p.error('the level goes from 2 to 100')
    if args.size is not None and not (args.opponent in ('random', 'stored') and 1 <= args.size <= 6):
        p.error('--size goes from 1 to 6, and only with random or stored')
    if (args.team or args.difficulty) and args.opponent != 'random':
        p.error('--team and --difficulty are only for random. The trainers have the teams from the game')
    if (args.store is not None or args.latest) and args.opponent != 'random':
        p.error('--store and --latest are only for random')
    if args.store is not None and not 0 <= args.store <= 5000:
        p.error('the Pico has room for 5000 teams')
    if args.restart and args.opponent != 'gauntlet':
        p.error('--restart is only for gauntlet')
    if args.latest:
        make_usage.update()
    if args.opponent == 'list':
        list_trainers()
    elif args.opponent == 'review':
        review_file(args.file)
    elif args.opponent == 'stored' or args.store is not None:
        watch(stored(args))
    elif args.opponent == 'gauntlet':
        watch(gauntlet(args, chosen))
    else:
        watch(one_by_one(*opponent(args), args.stats))


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nStopped.')
