"""The whole box in the emulator: a small party against the AI, somebody watching on the Mac, and things going wrong."""
import contextlib, io, json, multiprocessing, pathlib, random, tempfile, traceback
import play, session_test, sync_test as t
from opponents import SKILLS, TRAINERS, scaled
from random_teams import random_team
from review import review
from battle_link import Match
from gen1_battle import BATTLE
from gen1_duel import Duel, check_team, party_of, split
from mac_engine import Engine

PLAYER = [('Mew', 5, ['Pound']), ('Charmander', 6, ['Scratch', 'Growl']), ('Pidgey', 3, ['Gust'])]
PER_FRAME = 5                                   # pieces of work the Pico has time for between two bytes


def game(seed, player=PLAYER, team=play.TEAM, think=3000):
    g = t.Game(seed, t.ALL, quick=True, theirs=party_of(play.build_team(player, 'RED')), mine=party_of(play.build_team(team)))
    g.usb('TEAM ' + play.build_team(team).hex())
    g.box.pick, g.box.think = None, think       # the real AI, thinking at the Pico's speed
    def catch_up():
        for _ in range(PER_FRAME):
            if not g.box.work(): break
        assert not g.pico.fled, g.pico.message
    g.box.catch_up = catch_up
    return g


def your_party(seed):
    random.seed(seed)                           # the AI's dice
    g = game(seed); out = g.play()
    return out, g.turns, g.s.late


def watching(restart):
    """Follow a battle with play.py, or start play.py in the middle of it."""
    g = game(5 + restart); play.LOGS = pathlib.Path(tempfile.mkdtemp()); out = io.StringIO()
    class Done(Exception): pass
    g.to_battle(); up = next_press = 0; end = False
    def wait():                                 # one step of the Game Boy between two looks at the Pico
        nonlocal up, next_press, end
        if end: raise Done
        s = g.s; hit = s.step(); g.box.catch_up(); f = s.frames
        if up and f >= up: t.L.gb_buttons(s.g, 0); up = 0
        name = t.BP[hit][2] if hit is not None else ''
        if name == 'turn': g.compare(); g.turns += 1
        if name == 'end': end = True            # one more look
        if name == 'menu' and not up and f >= next_press and g.box.duel:
            t.L.gb_buttons(s.g, g.menu()); up, next_press = f + 3, f + 9
        assert f < 90000, 'stuck'
    while restart and not (g.box.duel and len(g.box.duel.log) == 3): wait()
    m = Match(g.usb); after = random_team(2, random.Random(1)); changed = []
    with contextlib.redirect_stdout(out):
        try: play.play(m, wait, lambda: changed.append(play.load(g.usb, 'RANDOM', after, 'easy', g.box.work)))
        except Done: pass
    assert m.duel.battle.raw() == g.box.duel.battle.raw(), 'the Mac shows something else than the Pico played'
    assert changed == [True] and g.pico.team == play.build_team(after, 'RANDOM') and g.box.think == SKILLS['easy'], 'no new team after the battle'
    saved, = play.LOGS.iterdir(); d = json.loads(saved.read_text()); x = {k: bytes.fromhex(d[k]) for k in ('random', 'player', 'ai', 'swaps')}
    again = Duel(Engine(), x['random'], party_of(x['player']), party_of(x['ai']))
    for p in x['swaps']: again.swapped(p >> 4, p & 15)
    assert again.battle.raw() == m.duel.battle.raw() and play.result(again) == d['result'] != 'unfinished', d['result']
    text = out.getvalue()
    if restart:
        assert 'carrying on after 3 turns' in text and 'Your chance to win' in text
        return 'Mac program started in the middle: shows the same battle, %s' % d['result']
    return text[:900] + '...\n' + text[-330:] + 'Watched on the Mac: %d turns compared with the game, the saved battle replays the same' % g.turns


def trouble(when):
    """The engine fails in the middle of a battle. The Pico has to run, so the player is not stuck."""
    team = [('Squirtle', 30, ['Surf']), ('Pidgey', 5, ['Gust'])] if when == 'your Pokemon fainted' else play.TEAM
    player = PLAYER if when != 'our Pokemon fainted' else [('Mew', 60, ['Psychic']), ('Charmander', 6, ['Scratch'])]
    g = game(7, player, team, think=200); s = g.s; box = g.box; failed = [0]; go_on = box._work
    def work(trade):
        d = box.duel
        if d and not d.over and not failed[0] and {'our Pokemon fainted': d.kind1 == t.SWITCH, 'your Pokemon fainted': d.kind0 == t.SWITCH,
                                                   'in the middle of a turn': len(d.log) == 2}[when]:
            failed[0] = 1; raise ValueError('test')
        return go_on(trade)
    box._work = work; player_choice = [t.MOVE | 1 << 2]
    g.to_battle(); up = ready = 0; start = s.frames
    while True:
        assert s.frames < start + 60000, 'stuck'
        hit = s.step()
        for _ in range(PER_FRAME): box.work()
        if up and s.frames >= up: t.L.gb_buttons(s.g, 0); up = 0
        if hit is None: continue
        name = t.BP[hit][2]
        if name == 'end': break
        if name == 'menu' and not up and s.frames >= ready:
            y, x, cur = s.peek(0xCC24, 3)       # simple player: first move, or the second Pokemon
            b = (t.LEFT if x == 15 else t.UP if cur else t.A) if y == 14 else t.A if (y, x) != (1, 0) or cur == 1 else t.DOWN
            t.L.gb_buttons(s.g, b); up, ready = s.frames + 3, s.frames + 9
    assert failed[0] and g.pico.fled and g.pico.message.startswith('ran from the battle: test'), g.pico.message
    s.run(900); assert s.peek(0xD35E) == 0xF0, 'not back in the room'
    assert g.usb('TEAM ' + play.build_team(play.TEAM[:1]).hex())        # the team can be changed now
    number = g.pico.battles
    for _ in range(40):                         # sit down again
        s.press(t.A, 4, 30); box.work()
        if g.pico.battles > number: break
    s.run(600)
    for _ in range(PER_FRAME): box.work()
    assert g.pico.battles == number + 1 and box.duel and not g.pico.fled and len(party_of(g.pico.team)) == 1, 'no rematch'
    return 'engine trouble (%s): the Pico ran, back in the room, new team, next battle starts' % when


def trainer(name):
    """A trainer from the game at the player's level."""
    skill, team = TRAINERS[name]
    random.seed(9)
    g = game(9, team=scaled(team, 6), think=SKILLS[skill])
    return '%s (%s) at level 6: %s in %d turns' % (name, skill, g.play(), g.turns)


def strangers(seed):
    """Random teams on both sides, at their own levels or low ones."""
    random.seed(seed); r = random.Random(seed)
    size, level = r.randint(1, 6), r.choice((None, None, 5, 30))
    ours, theirs = (scaled(x, level) if level else x for x in (random_team(size, r), random_team(size, r)))
    g = game(seed, theirs, ours, think=200)
    return g.play(), g.turns, g.s.late


def new_team(_):
    """A new random team for the next battle, without leaving the room."""
    r = random.Random(3); teams = [random_team(3, r) for _ in range(3)]
    g = game(12, team=teams[0], think=100); out = [g.play()]
    for team in teams[1:]:
        with contextlib.redirect_stdout(io.StringIO()) as shown:
            assert play.load(g.usb, 'RANDOM', team, 'normal', g.box.work)
        assert '3 Pokemon' in shown.getvalue() and team[0][0] not in shown.getvalue(), 'the team is no surprise'
        session_test.again(g); out.append(g.play())
        assert g.pico.team == play.build_team(team, 'RANDOM') and party_of(g.pico.team) == party_of(play.build_team(team))
    return 'a new random team for every battle: %s, %d turns compared' % (out, g.turns)


def many_teams(_):
    r = random.Random(2)
    for i in range(1200):
        size = i % 6 + 1; team = random_team(size, r)
        check_team(play.build_team(scaled(team, r.randint(2, 100)), 'RANDOM'))
        assert len({mon[0] for mon in team}) == size and all(len(set(mon[2])) == 4 for mon in team), team
    return '1200 random teams made, all of them allowed'


def look_back(seed):
    """The review replays a battle between random teams and ends where the game did."""
    g = t.Game(seed, t.ALL, quick=True)
    g.play()
    p, d = g.pico, g.box.duel
    rng, theirs = split(p.rx[:p.count])
    again, moments = review(g.box.engine, rng, theirs, p.team, p.log, battles=10)
    assert again.battle.raw() == d.battle.raw() and again.log == d.log
    assert [m.chosen for m in moments] == [mine for mine, _ in d.log]
    return 'looked back at a battle of %d choices, %d of them after both fainted' % (len(moments), len(p.log) - len(moments))


def refused(_):
    """Commands that would spoil a battle."""
    g = game(8); g.to_battle(); answers = []
    while g.pico.state != BATTLE: g.s.step()
    assert g.usb('THINK 40') == 'thinking 40 battles ahead' and g.box.think == 40
    for line in ('THINK 0', 'THINK lots', 'TEAM ' + play.build_team(play.TEAM[:1]).hex(), 'TEAM ' + play.build_team([('Mew', 5, ['Metronome'])]).hex(), 'TEAM 00', 'CHOOSE 0 1'):
        try: answers.append('ACCEPTED ' + g.usb(line))
        except ValueError as e: answers.append(str(e))
    assert not any('ACCEPTED' in a for a in answers), answers
    return 'refused during a battle: ' + ' | '.join(answers)


def call(a):
    f, x = a
    try: return f(x)
    except Exception: return 'FAIL %s(%s): %s' % (f.__name__, x, traceback.format_exc(limit=-3))


if __name__ == '__main__':
    with multiprocessing.Pool(6) as p:
        extra = p.map_async(call, [(watching, 0), (watching, 1), (refused, 0), (new_team, 0), (many_teams, 0)] + [(trainer, n) for n in ('bugcatcher', 'brock', 'koga', 'champion')] + [(look_back, i) for i in range(300, 306)] + [(trouble, w) for w in ('in the middle of a turn', 'our Pokemon fainted', 'your Pokemon fainted')], 1)
        others = p.map_async(call, [(strangers, i) for i in range(500, 518)], 1)
        r = p.map(call, [(your_party, i) for i in range(40)], 1)
        bad, good = [x for x in r if isinstance(x, str)], [x for x in r if not isinstance(x, str)]
        print('Small party against the AI, player choosing at random: %d of 40 in step, %d turns, player won %d, late replies %d'
              % (len(good), sum(k for _, k, _ in good), sum(w == 'win' for w, _, _ in good), sum(l for _, _, l in good)))
        for b in bad[:2]: print(b)
        r = others.get(); good = [x for x in r if not isinstance(x, str)]
        print('Random teams on both sides: %d of %d in step, %d turns, late replies %d' % (len(good), len(r), sum(k for _, k, _ in good), sum(l for _, _, l in good)))
        for b in [x for x in r if isinstance(x, str)][:2]: print(b)
        for x in extra.get(): print(x)
