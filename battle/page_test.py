"""The page that the Pico serves by itself: does it do the same in the browser as the programs here do in Python?

The JavaScript runs in jsc, which is part of macOS.
"""
import contextlib, itertools, json, multiprocessing, os, pathlib, random, subprocess, sys, tempfile, threading, time, traceback, urllib.error
import box_test, lab, legal, make_page, session_test, suite, team_store, trade_test, trading
from gen1_duel import party_of, split
from gen1_trade import PREAMBLE
from mac_engine import Engine
from opponents import GAUNTLET, STATS, TRAINERS, lowest_level, scaled
from whole_pico import Radio, Whole
from whole_test import PATIENT

JSC = '/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc'
HARNESS = """
globalThis.URLSearchParams = class { constructor(q) { this.q = (q || '').split('&').filter(Boolean).map(x => x.split('=').map(decodeURIComponent)); } [Symbol.iterator]() { return this.q[Symbol.iterator](); } };
globalThis.atob = text => { const letters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'; let out = '', bits = 0, n = 0;
  for (const c of text) { if (c === '=') break; bits = bits << 6 | letters.indexOf(c); n += 6; if (n >= 8) { n -= 8; out += String.fromCharCode(bits >> n & 255); } } return out; };
const kept = {}, store = {getItem: k => k in kept ? kept[k] : null, setItem: (k, v) => { kept[k] = v; }}, K = kantoLab, plain = x => x instanceof Uint8Array ? K.hex(x) : x;
(async () => {
  const engine = await K.newEngine(WASM), send = async lines => { print('ASK ' + JSON.stringify(lines)); const a = JSON.parse(readline()); if (!a) throw new K.Lost('no answer'); return a; };
  const lab = new K.Lab(send, store, engine), battle = b => b.map(K.unhex);
  const can = {story: b => { const [duel, turns] = K.story(engine, battle(b)); return [K.result(duel), turns]; }, lookBack: b => K.lookBack(engine, battle(b)), split: raw => K.split(K.unhex(raw)).map(K.hex),
    readOffer: b => K.readOffer(K.unhex(b)), impossible: b => K.impossible(K.unhex(b)), look: async () => { await lab.look(); await lab.reviewing; return lab.state; }, state: () => lab.state,
    get: path => lab.get(path), post: (path, data) => lab.post(path, data), kept: () => kept, movesAt: (who, level, ours) => K.movesAt(who, level, ours ? K.OURS : K.ALL_MOVES)};
  for (let line; (line = readline());) {
    const [what, ...args] = JSON.parse(line);
    try { print(JSON.stringify({is: plain(await (can[what] || K[what])(...args)) ?? null})); } catch (e) { print(JSON.stringify({wrong: e.message})); }
  }
})().catch(e => print(JSON.stringify({wrong: '' + e})));
"""


class Browser:
    """send(lines): asks the Pico"""

    def __init__(self, send=None):
        f = pathlib.Path(tempfile.mkdtemp()) / 'page.js'; f.write_text(make_page.script() + HARNESS, encoding='utf-8')
        self.p, self.send = subprocess.Popen([JSC, str(f)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8'), send

    def __getattr__(self, what):
        def call(*args):
            self.p.stdin.write(json.dumps([what, *args]) + '\n'); self.p.stdin.flush()
            while (line := self.p.stdout.readline()).startswith('ASK '):
                self.p.stdin.write(json.dumps(self.send(json.loads(line[4:]))) + '\n'); self.p.stdin.flush()
            answer = json.loads(line)
            if 'wrong' in answer: raise ValueError(answer['wrong'])
            return answer['is']
        return call


def python(f, *args):
    try: return f(*args), None
    except ValueError as e: return None, str(e)


def same(js, py, args, more=()):
    """Both give the same, or both refuse."""
    ours, theirs = python(py, *args), python(js, *args, *more)
    ours = json.loads(json.dumps(ours[0].hex() if isinstance(ours[0], bytes) else ours[0])), ours[1]
    assert ours[0] == theirs[0] and bool(ours[1]) == bool(theirs[1]), (args, ours, theirs)
    return ours[1]


def what_is_possible(part):
    """Which moves every Pokemon can know at every level, and which go together."""
    b, r, n, odd = Browser(), random.Random(part), 0, 0
    for who in sorted(legal.DATA)[part::4]:
        assert b.lowest(who) == legal.lowest(who), who
        for level in {2, legal.lowest(who), 100, *r.sample(range(2, 101), 5)}:
            can, usual = trading.moves(who, level); assert b.movesAt(who, level, False) == [can, usual], (who, level)
            can = sorted(m for m in legal.OURS if legal.can_know(who, level, [m])); assert b.movesAt(who, level, True) == [can, legal.fit(who, level)], (who, level)
        for _ in range(25):
            level = r.randint(2, 100); known = r.sample(trading.moves(who, 100)[0], min(4, len(trading.moves(who, 100)[0])))
            wrong = legal.problem(who, level, known); assert b.problem(who, level, known) == wrong, (who, level, known); odd += 'together' in (wrong or ''); n += 1
    return 'possible moves: the same for %d Pokemon, and for %d random sets (%d with moves that do not go together)' % (len(sorted(legal.DATA)[part::4]), n, odd)


def pokemon_and_teams(_):
    """Pokemon to trade, trainers at every level, the gauntlet and wrong things."""
    b, r, n = Browser(), random.Random(3), 0
    offer = lambda x: trading.build(**x); js_offer = lambda x: b.buildOffer(x)
    for who in sorted(lab.BASE):
        for _ in range(4):
            x = dict(pokemon=who, level=r.choice((2, 3, 100, r.randint(2, 100))), moves=r.sample(trading.MOVES, r.randint(1, 4)), trainer=r.choice(('A', 'PICO', 'Ash', 'ABCDEFGHIJ')), number=r.randint(0, 65535),
                     dvs=r.choice(('max', 'shiny', [r.randint(0, 15) for _ in range(4)])), training=r.choice(list(trading.TRAINING)))
            assert not same(js_offer, offer, [x]); block = trading.build(**x); assert b.readOffer(block.hex()) == json.loads(json.dumps(trading.read(block))), x; n += 1
    good = {**trading.FIRST, 'number': 1, 'dvs': 'max'}
    for wrong in (dict(pokemon='Nobody'), dict(level=1), dict(level=101), dict(level='5'), dict(moves=[]), dict(moves=['Surf'] * 2), dict(moves=['']), dict(moves='Surf'), dict(trainer=''), dict(trainer='ELEVENCHARS'), dict(trainer='AB8'),
                  dict(trainer='<b>'), dict(trainer=5), dict(number=None), dict(number=65536), dict(dvs='best'), dict(dvs=[15] * 3), dict(dvs=[16, 0, 0, 0]), dict(training='x')): assert same(js_offer, offer, [{**good, **wrong}]), wrong
    teams = 0
    for who, (_, team) in TRAINERS.items():
        assert b.lowestLevel(team) == lowest_level(team)
        for level in range(2, 101, 1 if who in ('koga', 'champion') else 7):
            if same(b.scaled, scaled, [team, level]): continue
            now = scaled(team, level)
            for stats in ('trainer', 'max'): same(b.buildTeam, lab.build_team, [now, who.upper(), stats]); teams += 1
    assert same(b.buildTeam, lab.build_team, [[('Venusaur', 5, ['Tackle'])], 'ME', 'max']) and same(b.buildTeam, lab.build_team, [[], 'ME', 'max'])
    for args in ((None, None, 'trainer'), (50, None, 'trainer'), (100, 'easy', 'max'), (37, 'expert', 'trainer'), (12, None, 'trainer')): same(b.gauntletFile, team_store.gauntlet, args)
    return '%d Pokemon to trade and %d teams: the same bytes. The gauntlet too' % (n, teams)


def fights(part):
    """Battles with random teams, and your own saved ones: every turn, and the chances afterwards."""
    b, turns, worst, results = Browser(), 0, 0, []
    mine = [lab.read_battle(p)[1] for p in lab.saved_battles()] if part == 0 else []
    if part:
        import sync_test
        for seed in (part, part + 100):
            g = sync_test.Game(seed, sync_test.ALL, quick=True, size=2 + part); 
            with contextlib.suppress(sync_test.Mismatch): g.play()
            rng, theirs = split(g.pico.rx[:g.pico.count]); mine.append((rng, theirs, g.pico.team, bytes(g.pico.log))); g.s.close()
    for battle in mine:
        duel, told = lab.story(Engine(), *battle); hexed = [x.hex() for x in battle]
        assert b.story(hexed) == [lab.result(duel), [dict(did=list(t.did), out=[f._asdict() for f in t.out], left=t.left) for t in told]]
        assert b.impossible(hexed[1]) == lab.impossible(battle[1])
        look, theirs = lab.look_back(Engine(), *battle), b.lookBack(hexed)
        for mine_, other in zip(look.choices, theirs['choices'], strict=True):
            worst = max(worst, abs(mine_.before - other['before']), abs(mine_.left - other['left'])); assert (mine_.number, mine_.chosen) == (other['number'], other['chosen'])
        assert (look.ran is None) == (theirs['ran'] is None) and (look.luck is None) == (theirs['luck'] is None)
        turns += len(told) - 1; results.append(lab.result(duel))
    return 'battles told in the browser: %d, %d turns, all the same. The chances differ by %.2f points at most (%s)' % (len(mine), turns, worst, ', '.join(sorted(set(results))))


class Open:
    """The page, open in a browser and looking at the Pico again and again. All of it needs the Pico's time to go by."""

    def __init__(self, whole):
        self.whole, self.away, self.closed, self.state, self.todo, self.wrong = whole, False, False, None, [], None
        self.b = Browser(self.send); threading.Thread(target=self.live, daemon=True).start()

    def send(self, lines):
        if self.away: return None
        try: status, body, _ = self.whole.get('/ask', lines)
        except (OSError, urllib.error.URLError): return None
        assert status == 200, body
        return json.loads(body)

    def live(self):
        try:
            while not self.closed:
                while self.todo: what, out = self.todo.pop(0); out.append(python(getattr(self.b, what[0]), *what[1:]))
                self.state = self.b.look(); time.sleep(0.002)
        except BaseException as e: self.wrong = e

    def later(self, *what): out = []; self.todo.append((what, out)); return out

    def do(self, *what):
        out = self.later(*what); self.wait('an answer', lambda: out)
        if out[0][1]: raise ValueError(out[0][1])
        return out[0][0]

    def wait(self, what, look, seconds=25):
        end = time.time() + seconds
        while not look():
            if self.wrong: raise self.wrong
            assert time.time() < end, ('never came: ' + what, {k: v for k, v in (self.state or {}).items() if k != 'battle'})
            self.whole.idle(1); time.sleep(0)

    def until(self, what, wanted): self.wait(what, lambda: self.state and wanted(self.state)); return self.state
    def battles(self): return json.loads(self.do('kept').get('battles', '[]'))


def games(_):
    """Opponents chosen on the page, and battles that it shows while they go on."""
    from ui_test import CREW
    g = box_test.game(51, CREW, think=300); g.usb = None; w = Whole(g.s, g.pico, g.box, wifi=PATIENT); g.usb = w.ask; act = []
    def catch_up():
        w.turn(5); time.sleep(0.0005)
        for f in act[:]:
            if f(): act.remove(f)
    g.box.catch_up = catch_up; a = Open(w); seen = {}
    state = a.until('connected', lambda s: s['connected'] and s['opponent']); assert state['opponent']['name'] == 'PICO' and state['gauntlet'] is None and state['offer'] is None and not state['battle']
    options = a.do('get', '/options'); assert len(options['trainers']) == 16 and len(options['pokemon']) == 150 and len(options['trade']['pokemon']) == 151 and 'difficulties' not in options and options['last'] == dict(size=6, level=50)
    for wrong in (dict(opponent='brock', level=3), dict(opponent='gauntlet', level=5)):
        try: a.do('post', '/choose', wrong); a.until('a message', lambda s: s['messages']); assert not a.state['waiting'] and 'lowest level' in str(a.state['messages']); break
        except ValueError as e: assert 'lowest level' in str(e)
    a.do('post', '/choose', dict(opponent='misty', level=30)); state = a.until('misty', lambda s: s['opponent']['name'] == 'MISTY' and not s['waiting'])
    assert max(level for _, level in state['opponent']['team']) == 30 and g.box.think == 40 and g.pico.team == lab.build_team(scaled(TRAINERS['misty'][1], 30), 'MISTY')
    # A second device opens the page in the middle of the battle, and a new opponent chosen there has to wait
    more = []
    def join():
        if g.box.duel and len(g.box.duel.log) >= 2: b = Open(w); more.append(b); return True
    def choose():
        if more and more[0].state and more[0].state['battle']:
            seen['joined'] = more[0].state['battle']; more[0].later('post', '/choose', dict(opponent='gauntlet', level=50, skill='easy')); return True
    act += [join, choose]; out = [g.play()]; assert not act, 'the battle was too short'; b = more[0]
    state = a.until('the end', lambda s: s['battle']['over'] and s['review']); other = b.until('the end', lambda s: s['battle']['over'] and s['review'])
    log = bytes(g.pico.log); rng, theirs = split(g.pico.rx[:g.pico.count]); duel, turns = lab.story(Engine(), rng, theirs, lab.build_team(scaled(TRAINERS['misty'][1], 30), 'MISTY'), log)
    want = [dict(did=list(t.did), out=[f._asdict() for f in t.out], left=t.left) for t in turns]
    assert state['battle']['turns'] == other['battle']['turns'] == want and state['battle']['result'] == lab.result(duel) and state['battle']['opponent'] == 'MISTY'
    assert seen['joined']['turns'] == want[:len(seen['joined']['turns'])] and len(seen['joined']['turns']) >= 3 and not seen['joined']['over']
    state = b.until('gauntlet', lambda s: s['gauntlet'] and s['gauntlet']['on'] and s['opponent']['name'] == 'BROCK' and not s['waiting']); assert state['gauntlet'] == dict(on=True, at=0, count=13, lost=0, done=0)
    assert open('gauntlet.bin', 'rb').read() == team_store.gauntlet(50, 'easy', 'trainer'), 'not the same gauntlet'
    a.until('gauntlet', lambda s: s['gauntlet'] and s['gauntlet']['on'])
    # Again, and this time the phone loses the network in the middle
    act += [lambda: a.state['battle']['opponent'] == 'BROCK' and len(a.state['battle']['turns']) > 1 and (setattr(a, 'away', True) or True)]
    session_test.again(g); out.append(g.play()); assert not act
    state = a.until('lost', lambda s: not s['connected']); assert 'cannot reach' in state['problem'] and not state['going']
    a.away = False; state = a.until('the whole battle', lambda s: s['connected'] and s['battle']['result'] and s['battle']['over'] and s['review']); assert state['battle']['turns'] == b.until('the end', lambda s: s['battle']['opponent'] == 'BROCK' and s['review'])['battle']['turns']
    state = b.until('the next trainer', lambda s: s['gauntlet']['at'] + s['gauntlet']['lost']); assert state['opponent']['name'] == ['BROCK', 'MISTY'][state['gauntlet']['at']]
    b.do('post', '/choose', dict(opponent='gauntlet', restart=True)); b.until('from the start', lambda s: not s['waiting'] and s['gauntlet'] == dict(on=True, at=0, count=13, lost=0, done=0))
    b.do('post', '/choose', dict(opponent='stored')); state = b.until('none stored', lambda s: any('No teams are stored' in text for _, text in s['messages'])); assert state['gauntlet']['on']
    b.do('post', '/own', dict(name='ASH', team=[['Mew', 50, ['Psychic', 'Surf']]])); b.do('post', '/choose', dict(opponent=None)); b.until('own team', lambda s: s['opponent'] == dict(name='ASH', size=1, team=[['Mew', 50]])); assert not b.state['gauntlet']['on']
    # Every device kept both battles, once
    for x in (a, b):
        kept, listed = x.battles(), x.do('get', '/battles'); assert [k['result'] for k in kept] == [r['result'] for r in listed][::-1] and len(kept) == 2 and [r['opponent'] for r in listed] == ['BROCK', 'MISTY'], listed
        old = x.do('get', '/battle?id=' + listed[1]['id']); assert old['turns'] == want and old['review']['choices'] and old['over']
    a.closed = b.closed = True; assert g.s.late == 0 and w.exposed == 0
    return 'the page during battles: %s, two devices saw the same %d turns' % (out, len(want) - 1)


def trades(_):
    """Pokemon made on the page and traded on the Game Boy."""
    from pico_main import Box
    p = trade_test.gt.Trade(); s = trade_test.to_counter(trade_test.Sim(trade_test.pokecenter_save(), p)); w = Whole(s, p, Box(p), wifi=PATIENT); a = Open(w); have = lambda: [[trade_test.text(m['nick']), m['mon'][33]] for m in s.party()]
    make = lambda who, **more: a.do('post', '/trade', {**trading.FIRST, 'number': 12345, 'pokemon': who, **more})
    def see(what, wanted): s.run(20); return a.until(what, wanted)
    state = see('nothing', lambda s: s['trade']); assert not state['trade']['loaded'] and state['offer'] is None
    make('Haunter', dvs='shiny', training='light', trainer='ASH'); state = see('Haunter', lambda s: s['offer'] and s['trade']['loaded'] and not s['offering'])
    want = trading.build(**{**trading.FIRST, 'number': 12345, 'pokemon': 'Haunter', 'dvs': 'shiny', 'training': 'light', 'trainer': 'ASH'}); assert state['offer'] == json.loads(json.dumps(trading.read(want))) and w.ask('OFFER') == want.hex()
    trade_test.enter_trade_center(s); trade_test.sit(s); before = have()
    state = see('the parties', lambda s: s['trade']['shown']); assert state['trade']['party'] == before and state['trade']['shown'] == state['offer'], state['trade']
    make('Kadabra', level=9, moves=['Surf', 'Splash']); state = see('Kadabra', lambda s: s['offer']['pokemon'] == 'Kadabra'); assert state['trade']['shown']['pokemon'] == 'Haunter' and 'level 9' in state['offer']['impossible']
    trade_test.pick_and_trade(s, 1); suite.done(s)
    state = see('a trade', lambda s: s['trade']['done'] and s['trade']['shown']); assert state['trade']['done'][0][1:] == [before[1], ['GENGAR', 40]] and state['trade']['party'] == have() and state['trade']['shown']['pokemon'] == 'Kadabra', state['trade']
    got = s.party()[-1]; assert (got['mon'][8:29], got['ot']) == (want[27:48], want[:11])
    # A page that is opened now, on another device, knows what is on the Pico and on the table
    b = Open(w); state = b.until('the same', lambda s: s['trade'] and s['trade']['shown']); assert state['offer']['pokemon'] == state['trade']['shown']['pokemon'] == 'Kadabra' and state['trade']['party'] == have() and state['trade']['done'] == []
    a.away = True; a.until('lost', lambda s: not s['connected']); make('Machoke', level=30); a.away = False; state = see('Machoke', lambda s: s['connected'] and s['offer']['pokemon'] == 'Machoke' and not s['offering'])
    b.until('there too', lambda s: s['offer']['pokemon'] == 'Machoke'); a.closed = b.closed = True; assert s.late == 0 and w.exposed == 0
    return 'trades from the page: %s' % ', '.join('%s for %s' % (gave[0], got[0]) for _, gave, got in state['trade']['done'])


def call(job):
    f, part = job
    try: return f(part)
    except BaseException: return 'FAIL %s(%s): %s' % (f.__name__, part, traceback.format_exc(limit=-3))


if __name__ == '__main__':
    assert make_page.PAGE.read_bytes() == make_page.page(), 'the page has changed: run make_page.py'
    jobs = [(games, 0), (trades, 0), (fights, 0), (fights, 1), (fights, 2), (pokemon_and_teams, 0), *((what_is_possible, i) for i in range(4))]
    with multiprocessing.Pool(8, maxtasksperchild=1) as p:      # one Pico in each process
        for r in p.imap(call, jobs): print(r)
