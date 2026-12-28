"""What the command line (play.py) and the web page (kanto_lab_UI.py) share.

Choosing the Pico's opponent, following its battles, saving them and looking back at them. Nothing here talks to the
player directly: messages go to say(), which is print() for play.py.
"""
import collections, datetime, json, pathlib, sys, time

HERE = pathlib.Path(__file__).parent
PROJ = HERE.parent
sys.path[:0] = [str(HERE), str(PROJ)]
import trade_builder as tb
from battle_link import Engine, Match           # this one also finds the folder with the Pico's code
import legal
import make_usage
import team_store
from opponents import DIFFICULTIES, GAUNTLET, SKILLS, TRAINERS, lowest_level, quality, scaled
from review import review
from strong_teams import new_team
from gen1_duel import MOVE, SWITCH, WIN, LOSE, TIE, Duel, check_team, party_of
from gen1_trade import NAME_LEN, MONS

NAME = 'PICO'                                   # your own opponent's name, at most 10 letters
TEAM = [                                        # its team, up to 6: Pokemon, level, 1 to 4 moves
    ('Squirtle', 5, ['Tackle', 'Tail_Whip']),
    ('Pidgey', 5, ['Gust', 'Sand_Attack']),
]
MY_TEAM = HERE / 'my_team.json'                 # the one made on the web page, which is used instead
LOGS = HERE / 'logs'                            # every battle is saved here
TRIES = 20                                      # right after a battle the Pico may need a moment
BUSY = 'a battle is going on', 'a battle with another team is going on'

table = lambda name: json.load(open(PROJ / name, encoding='utf-8'))
MOVES, BYTES = table('moves_with_pp.json'), {c: int(b) for b, c in table('char_byte.json').items()}
MOVE_NAMES = {m['id']: name.replace('_', ' ').upper() for name, m in MOVES.items()}
LETTERS = {b: c for c, b in BYTES.items()}
BY_NUMBER = {i: name for name, i in table('species.json').items()}


# Teams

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


def trainer_name(block):
    return text(block[:NAME_LEN])


def nickname(block, i):
    start = MONS + 6 * 44 + 6 * NAME_LEN + i * NAME_LEN
    return text(block[start:start + NAME_LEN])


def impossible(block):
    """What Gen 1 games alone cannot give in this party."""
    known = {m['id']: name for name, m in MOVES.items()}
    found = [legal.problem(BY_NUMBER.get(mon[0], 'MissingNo.'), mon[33], [known.get(m, '?') for m in mon[8:12] if m])
             for mon in party_of(block)]
    return [wrong.replace('_', ' ') for wrong in found if wrong]


def own_team():
    """(name, team) of your own opponent"""
    try:
        saved = json.loads(MY_TEAM.read_text(encoding='utf-8'))
        return saved['name'], [(who, level, list(moves)) for who, level, moves in saved['team']]
    except FileNotFoundError:
        return NAME, TEAM
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ValueError('%s cannot be read: %s' % (MY_TEAM, e))


def save_own_team(name, team):
    """Keep it for the next time. A ValueError if it is impossible."""
    if not 1 <= len(name) <= 10 or not set(name) <= set(BYTES):
        raise ValueError('the name has 1 to 10 letters that the game knows')
    for who, _, moves in team:
        if not moves or len(set(moves)) < len(moves):
            raise ValueError('%s needs 1 to 4 different moves' % who)
    check_team(build_team(team, name))
    new = MY_TEAM.with_suffix('.new')
    new.write_text(json.dumps(dict(name=name, team=team), indent=1), encoding='utf-8')
    new.replace(MY_TEAM)


# Following a battle

Fighter = collections.namedtuple('Fighter', 'name level hp full status')
# number: of the choice. did: what (you, the Pico) chose, None if there was nothing to choose. After it: out, the two
# Pokemon that are out, and left, for each side which of the team can still fight.
Turn = collections.namedtuple('Turn', 'number did out left')


def _fighter(blocks, b, player):
    """The Pokemon that is out."""
    raw, teams = b.raw(), bytes(b.teams)
    i = b.order(player)[0] - 1
    m, s = 88 * player + 32 + 8 * i, 108 * player + 18 * i
    st = raw[m + 6]
    status = ('asleep' if st & 7 else 'poisoned' if st & 8 else 'burned' if st & 16 else 'frozen' if st & 32
              else 'paralyzed' if st & 64 else '')
    return Fighter(nickname(blocks[player], i), teams[s + 16], raw[m] | raw[m + 1] << 8, teams[s] | teams[s + 1] << 8, status)


def _left(blocks, b, player):
    raw = b.raw()
    return [any(raw[88 * player + 32 + 8 * i:][:2]) for i in range(len(party_of(blocks[player])))]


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


def story(engine, rng, theirs, ours, swaps):
    """Replay a battle. Returns the Duel and a Turn for every choice. Number 0 is how it began."""
    blocks = theirs, ours
    duel = Duel(engine, rng, party_of(theirs), party_of(ours))
    look = lambda number, did: Turn(number, did, *([f(blocks, duel.battle, p) for p in (0, 1)] for f in (_fighter, _left)))
    turns, before = [look(0, (None, None))], duel.battle.raw()
    for swap in swaps:
        duel.swapped(swap >> 4, swap & 15)
        if len(duel.log) == len(turns):         # after a double faint the first swap is only a repeat
            turns.append(look(len(turns), tuple(describe(blocks, p, duel.log[-1][p], before) for p in (0, 1))))
            before = duel.battle.raw()
    return duel, turns


def told(match):
    """The turns of the battle that is being played."""
    return story(match.engine, match.rng, match.theirs, match.block, match.raw_log)[1]


def result(duel):
    if duel.ran:
        return 'you ran' if duel.ran == 1 else 'the AI ran'
    # When both teams faint together, the game tells both players YOU LOSE.
    return {WIN: 'you win', LOSE: 'you lose', TIE: 'both teams fainted'}.get(duel.result, 'unfinished')


def follow(match, wait=lambda: time.sleep(0.05)):
    """Follow battles and save them, without an end. Yields ('start' or 'turn' or 'over', path of the saved battle)."""
    number = None
    while True:
        wait()
        if not match.poll() or match.duel is None:
            continue
        duel = match.duel
        new = match.number != number
        if new:
            number, seen, done = match.number, len(duel.log), False
            path = LOGS / datetime.datetime.now().strftime('%Y-%m-%d_%H.%M.%S.json')
        save(match, path)
        if new:
            yield 'start', path
        if len(duel.log) > seen:
            seen = len(duel.log)
            yield 'turn', path
        if duel.over and not done:
            done = True
            yield 'over', path


# Saved battles

def save(match, path):
    """Enough to replay the battle exactly."""
    LOGS.mkdir(exist_ok=True)
    path.write_text(json.dumps(dict(result=result(match.duel), random=match.rng.hex(), player=match.theirs.hex(),
                                    ai=match.block.hex(), swaps=match.raw_log.hex()), indent=1))


def saved_battles():
    """Where they are, the last one first"""
    return sorted(LOGS.glob('*.json'), reverse=True)


def read_battle(path):
    """(result, [what story() and look_back() need])"""
    try:
        saved = json.loads(pathlib.Path(path).read_text())
        return saved['result'], [bytes.fromhex(saved[k]) for k in ('random', 'player', 'ai', 'swaps')]
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ValueError('%s is not a saved battle: %s' % (path, e))


def last_player():
    """(how many Pokemon you brought to the last saved battle, their highest level)"""
    for path in saved_battles():
        try:
            party = party_of(read_battle(path)[1][1])
            return len(party), max(mon[33] for mon in party)
        except (ValueError, IndexError):
            pass
    return 6, team_store.LEVEL


# before: your chance to win in %, if you make no mistakes from here. left: what this choice made of it.
Choice = collections.namedtuple('Choice', 'number before chosen best left mistake')
# ran: your chance when you ran, or None. luck: what the dice and the Pico's choices were worth, None without a winner.
Look = collections.namedtuple('Look', 'choices ran luck')


def look_back(engine, rng, theirs, ours, swaps):
    """How likely you were to win before each choice, and where another one was better."""
    duel, moments = review(engine, rng, theirs, ours, swaps)
    choices, lost = [], 0
    for m in moments:
        if len(m.chances) > 1:
            name = lambda c: ('send out ' if c & 3 == SWITCH else '') + (option((theirs, ours), 0, c, m.raw) or 'nothing')
            choices.append(Choice(m.number, m.before, 'you ran' if m.chosen is None else name(m.chosen), name(m.best),
                                  m.before - m.lost, m.mistake))
            lost += m.lost * m.mistake
    ran = moments[-1].before if duel.ran == 1 else None
    luck = (100 if duel.result == WIN else 0) - moments[0].before + lost if choices and duel.result in (WIN, LOSE) else None
    return Look(choices, ran, luck)


# Choosing an opponent. The functions below return change(ask, first), which has to be called with each connection to the
# Pico (first is True) and after every battle. It returns False if a battle is in the way.

def check(args):
    """A ValueError if these settings do not go together."""
    if args.level is not None and not 2 <= args.level <= 100:
        raise ValueError('the level goes from 2 to 100')
    if args.size is not None and not (args.opponent in ('random', 'stored') and 1 <= args.size <= 6):
        raise ValueError('the size goes from 1 to 6, and is only for random or stored')
    if (args.team or args.difficulty) and args.opponent != 'random':
        raise ValueError('team and difficulty are only for random. The trainers have the teams from the game')
    if (args.store is not None or args.latest) and args.opponent != 'random':
        raise ValueError('store and latest are only for random')
    if args.store is not None and not 0 <= args.store <= 5000:
        raise ValueError('the Pico has room for 5000 teams')
    if args.restart and args.opponent != 'gauntlet':
        raise ValueError('restart is only for gauntlet')


def choose(args, say=print):
    """args: opponent (None for your own team), level, size, difficulty, team, skill, stats, store, latest and restart, as
    on the command line. A ValueError if the Pico cannot have this opponent."""
    check(args)
    chosen = bool(args.level or args.skill or args.stats)
    args.stats = args.stats or 'trainer'
    if args.latest:
        make_usage.update(say)
    if args.opponent == 'stored' or args.store is not None:
        return stored(args, say)
    if args.opponent == 'gauntlet':
        return gauntlet(args, chosen, say)
    return one_by_one(*opponent(args), args.stats, say)


def opponent(args):
    """(name, function that makes the team for the next battle, skill, kind of random team)"""
    if args.opponent in TRAINERS:
        name, (skill, team) = args.opponent, TRAINERS[args.opponent]
    else:
        name, team = (args.opponent, None) if args.opponent else own_team()
        skill = 'expert'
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
    return name.upper() if args.opponent else name, next_team, args.skill or skill, kind


def load(ask, name, team, skill, wait=lambda: time.sleep(0.05), stats='trainer', kind='mixed', say=print):
    """Give the Pico its next opponent. Returns False if it is in a battle with another one."""
    block = build_team(team, name, stats)
    for _ in range(TRIES):
        try:
            ask('TEAM ' + block.hex())
            break
        except ValueError as e:
            problem = e
            wait()
    else:
        say('Kept the old opponent: %s.' % problem)
        return False
    ask('THINK %d' % SKILLS[skill])
    # What is in a random team is a surprise
    say('%s is ready (%s, %s stats) with %s' % (name, skill, stats, '%d Pokemon (%s team)' % (len(team), kind) if name == 'RANDOM' else
                                      ', '.join('%s (level %d)' % mon[:2] for mon in team)))
    return True


def one_by_one(name, next_team, skill, kind, stats, say=print):
    """Give the Pico a team before every battle."""
    try:
        check_team(build_team(next_team(), name, stats))
    except ValueError as e:
        raise ValueError('The Pico cannot have this team: %s.' % e)
    loaded = None

    def change(ask, first):
        nonlocal loaded
        team = next_team()
        if first or team != loaded:
            loaded = team if load(ask, name, team, skill, stats=stats, kind=kind, say=say) else None
        return loaded is not None
    return change


def stored(args, say=print):
    """Let the Pico bring its stored teams, new ones first with args.store."""
    data, player, on = None, last_player(), False
    if args.store is not None:
        _, _, skill, kind = opponent(args)
        level = args.level or min(team_store.LEVEL, player[1])
        size = args.size if kind == 'best' and args.size else 6     # a smaller team is a part of these
        say('Making the teams...')
        teams = team_store.make_all(kind, size, level, args.stats, args.store or None, say)
        data = team_store.pack(teams, kind, args.stats, SKILLS[skill])

    def change(ask, first, wait=lambda: time.sleep(0.05)):
        nonlocal data, on
        if on and not first:
            say('The Pico has picked its next team.')
            return True
        for _ in range(TRIES):
            try:
                if data:
                    team_store.send(ask, data, say)
                    data = None
                count, think = ask('STOCK %d %d %d %d' % (args.size or 0, args.level or 0, *player)).split()
                break
            except ValueError as e:
                if str(e) not in BUSY:
                    raise
                wait()
        else:
            return False
        on = True
        ask('THINK %d' % (SKILLS[args.skill] if args.skill else int(think)))
        say('%s teams are stored on the Pico. It brings a new one to every battle, with or without this computer:\n%s, %s.' % (
            count, '%d Pokemon' % args.size if args.size else 'as many Pokemon as you did last time',
            'up to level %d' % args.level if args.level else 'up to your highest level then'))
        return True
    return change


def gauntlet(args=None, chosen=False, say=print):
    """Let the Pico bring the trainers of the gauntlet. chosen: use the settings in args, even if it has others already.
    Without args it only follows the gauntlet that the Pico is playing already."""
    data = go = place = None
    if args:
        go = 'NEW' if args.restart else 'GO'
        try:
            data = team_store.gauntlet(args.level, args.skill, args.stats)
        except ValueError as e:
            raise ValueError('The Pico cannot have these teams: %s.' % e)

    def begin(ask):
        """Send the trainers if the Pico does not have them yet. The player stays where they were."""
        try:
            stored = ask('GAUNTLET').split()[-1]
        except ValueError as e:
            if str(e) != 'no gauntlet is stored':
                raise
            stored = None
        if stored is None or chosen and stored != '%08x' % int.from_bytes(data[4:8], 'little'):
            team_store.send(ask, data, say)
        ask('GAUNTLET ' + go)

    def change(ask, first, wait=lambda: time.sleep(0.05)):
        nonlocal go, place
        for _ in range(TRIES):
            try:
                if go:
                    begin(ask)
                    go = None
                on, at, count, lost, done, counted = [int(x) for x in ask('GAUNTLET').split()[:6]]
                if first or counted:
                    break
            except ValueError as e:
                if str(e) not in BUSY:
                    raise
            wait()
        else:
            if go:
                return False
        if not on:
            say('Another program has ended the gauntlet. Start this one again to go on.')
            return True
        if place and not first:
            was, had, times = place
            who = GAUNTLET[was].upper()
            if done > times:
                say('You beat %s and finished the gauntlet, with %d battle%s lost on the way!' % (who, had, 's' * (had != 1)))
            elif at > was:
                say('You beat %s!' % who)
            elif lost == had:
                say('That battle does not count.')
            else:
                say('%s won. %s' % (who, 'Try again.' if at == was else 'As in the game, you start again at %s.' % GAUNTLET[at].upper()))
        place = at, lost, done
        party = party_of(bytes.fromhex(ask('OURS')))
        say('Gauntlet: [%s] %d of %d beaten, %d lost%s. Next is %s with %s.' % (
            ('#' * at).ljust(count, '.'), at, count, lost, ', finished %d time%s before' % (done, 's' * (done != 1)) if done else '',
            GAUNTLET[at].upper(), ', '.join('%s (level %d)' % (BY_NUMBER[mon[0]], mon[33]) for mon in party)))
        return True
    return change
