"""The web page's program (kanto_lab_UI.py) with the Pico in the emulator, asked over the web as the page does."""
import contextlib, json, multiprocessing, pathlib, sys, tempfile, threading, time, traceback, urllib.error, urllib.parse, urllib.request
import box_test, lab, session_test, suite, team_store, trade_test, trading
from gen1_battle import BATTLE
from gen1_duel import party_of
from gen1_gauntlet import Gauntlet
from gen1_teams import Stock
from pico_main import Box, usb
sys.path.insert(0, str(lab.PROJ))
import kanto_lab_UI as ui

CREW = [('Tauros', 50, ['Body_Slam', 'Earthquake', 'Hyper_Beam', 'Blizzard']), ('Snorlax', 50, ['Body_Slam', 'Rest', 'Blizzard', 'Surf']),
        ('Starmie', 50, ['Surf', 'Blizzard', 'Thunderbolt', 'Psychic'])]


class Plugged:
    """A Pico in the emulator. The page's program and the Game Boy take turns with it, as over USB."""

    def __init__(self, seed, pace=0.0001, player=CREW):
        folder = tempfile.mkdtemp() + '/'
        self.game = g = box_test.game(seed, player)
        keepers = [Stock(g.pico, g.box, folder), Gauntlet(g.pico, g.box, folder)]
        self.command, self.turn, self.pulled, self.pace = usb(g.pico, g.box, *keepers), threading.RLock(), False, pace
        work = g.box.catch_up
        def catch_up():
            self.turn.release(); time.sleep(self.pace); self.turn.acquire()
            work()
            for keeper in keepers: keeper.work()
        g.box.catch_up = catch_up

    @contextlib.contextmanager
    def connect(self):
        if self.pulled: raise ConnectionError('no Pico found on USB')
        yield self

    def ask(self, line):
        with self.turn:
            if self.pulled: raise ConnectionError(ui.pico_link.BUSY)
            return self.command(line)

    def battle(self):
        """Play one from the attendant or the last one's end to its own end."""
        with self.turn:
            if self.game.pico.battles: session_test.again(self.game)
            return self.game.play()


class Room(Plugged):
    """A Pico without a Pokemon to trade, and a Game Boy at the Cable Club counter."""

    def __init__(self):
        self.pico = p = trade_test.gt.Trade()
        self.s = s = trade_test.to_counter(trade_test.Sim(trade_test.pokecenter_save(), p))
        self.command, self.turn, self.pulled = usb(p, Box(p)), threading.RLock(), False
        run = s.run
        def frames(n):
            for _ in range(n):
                self.turn.release(); time.sleep(0.0005); self.turn.acquire()
                run(1)
        s.run = frames; self.turn.acquire()

    def ask(self, line):
        while True:                             # the real one does not listen while the two sides swap their parties
            with self.turn:
                if self.pulled or not self.pico.busy: return super().ask(line)
            time.sleep(0.001)

    def wait(self, look, *what):
        """Let the Game Boy run while the page waits for something."""
        out = []; t = threading.Thread(target=lambda: out.append(look(*what))); t.start()
        while t.is_alive(): self.s.run(1)
        assert out, 'never came'
        return out[0]


class Browser:
    def __init__(self, connect):
        folder = pathlib.Path(tempfile.mkdtemp())
        lab.LOGS, lab.MY_TEAM, ui.pico_link.OFFER = folder / 'logs', folder / 'my_team.json', folder / 'last_offer.bin'
        self.server = ui.serve(0, connect)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def get(self, path, data=None, **headers):
        """(status, what came back)"""
        body = None if data is None else data if isinstance(data, bytes) else json.dumps(data).encode()
        asked = urllib.request.Request('http://127.0.0.1:%d%s' % (self.server.server_port, path), body,
                                       {'Content-Type': 'application/json', **{k.replace('_', '-'): v for k, v in headers.items()}})
        try:
            with urllib.request.urlopen(asked, timeout=30) as f: status, raw = f.status, f.read()
        except urllib.error.HTTPError as e: status, raw = e.code, e.read()
        return status, raw.decode() if path == '/' else json.loads(raw)

    def until(self, what, wanted, seconds=30):
        """Wait for news, as the page does, until the state is like this."""
        end, seen = time.time() + seconds, -1
        while time.time() < end:
            _, state = self.get('/state?seen=%d' % seen); seen = state['version']
            if wanted(state): return state
        raise AssertionError('never came: %s, but %s' % (what, {k: v for k, v in state.items() if k != 'battle'}))

    def choose(self, **what):
        status, answer = self.get('/choose', what)
        assert status == 200, answer

    def make(self, **what):
        status, answer = self.get('/trade', {**trading.FIRST, 'number': 12345, **what})
        assert status == 200, answer


def refused(_):
    """What the program must not accept, from the page or from others. The Pico is not plugged in."""
    def nothing(): raise ConnectionError('no Pico found on USB')
    b = Browser(nothing); bad = []
    status, page = b.get('/'); assert status == 200 and '<title>Kanto Lab</title>' in page
    assert b.get('/state', Host='evil.example')[0] == b.get('/options', Host='')[0] == 403
    assert b.get('/choose', b'{"opponent": "brock"}', Content_Type='text/plain')[0] == 403
    assert [b.get(x)[0] for x in ('/nothing', '/kanto_lab_UI.py', '/../README.md')] == [404] * 3
    for path in ('/battle?id=../../README', '/battle?id=', '/battle', '/moves?pokemon=Nobody&level=5', '/moves?pokemon=Mew&level=x', '/state?seen=x'):
        status, answer = b.get(path); assert status == 400 and answer['error'], path
    for sent in (dict(opponent='nobody'), dict(opponent='brock', level=3), dict(opponent='brock', level=101), dict(opponent='brock', level='9'), dict(opponent='brock', size=3), dict(opponent='brock', restart=True),
                 dict(opponent='random', size=7), dict(opponent='random', difficulty='x'), dict(opponent='random', store=9999), dict(opponent='list'), dict(other=1), [], b'{', b'x' * 20000):
        status, answer = b.get('/choose', sent); assert status == 400 and answer['error'], sent
        bad.append(answer['error'])
    for name, team in (('', [['Mew', 5, ['Pound']]]), ('ELEVENCHARS', [['Mew', 5, ['Pound']]]), ('PICO', []), ('PICO', [['Mew', 5, ['Pound']]] * 7), ('PICO', [['Venusaur', 5, ['Tackle']]]),
                       ('PICO', [['Mew', 5, ['Metronome']]]), ('PICO', [['Mew', 5, []]]), ('PICO', [['Mew', 5, ['Pound', 'Pound']]]), ('PICO', [['Mew', 5, ['Nothing']]]), ('<b>', [['Mew', 5, ['Pound']]])):
        status, answer = b.get('/own', dict(name=name, team=team)); assert status == 400 and answer['error'], (name, team)
        assert not lab.MY_TEAM.exists()
    for wrong in (dict(pokemon='Nobody'), dict(level=1), dict(level=101), dict(level='5'), dict(level=True), dict(moves=[]), dict(moves=['Surf'] * 2), dict(moves=['']), dict(moves='Surf'), dict(moves=['Surf', 'Fly', 'Cut', 'Strength', 'Flash']),
                  dict(trainer=''), dict(trainer='ELEVENCHARS'), dict(trainer='AB8'), dict(trainer='<b>'), dict(trainer=5), dict(number=None), dict(number=65536), dict(number=-1), dict(dvs='best'), dict(dvs=[15] * 3), dict(dvs=[16, 0, 0, 0]), dict(dvs=None),
                  dict(training='x'), dict(training=5), dict(other=1)):
        status, answer = b.get('/trade', {**trading.FIRST, 'number': 1, **wrong}); assert status == 400 and answer['error'], wrong
        bad.append(answer['error'])
    assert b.get('/trade', [])[0] == b.get('/trade', trading.FIRST)[0] == b.get('/trade-moves?pokemon=Nobody&level=5')[0] == 400 and not ui.pico_link.OFFER.exists()
    state = b.until('no Pico', lambda s: s['problem']); assert not state['offering'] and not state['connected'] and not state['waiting']
    assert b.get('/battles') == (200, [])
    _, options = b.get('/options'); assert len(options['trainers']) == 16 and len(options['pokemon']) == 150 and options['own']['name'] == 'PICO'
    for who, lowest in options['pokemon']:      # the page's first suggestion has to work, at every Pokemon's lowest level
        _, (can, usual) = b.get('/moves?pokemon=%s&level=%d' % (urllib.parse.quote(who), lowest))
        assert set(usual) <= set(can) and b.get('/own', dict(name='ME', team=[[who, lowest, usual]]))[0] == 200, (who, lowest, usual)
    assert len(options['trade']['pokemon']) == 151 and len(options['trade']['moves']) == 165
    for who in options['trade']['pokemon']:
        _, (can, usual) = b.get('/trade-moves?pokemon=%s&level=5' % urllib.parse.quote(who)); assert usual and set(usual) <= set(can) <= set(options['trade']['moves']), who
        b.make(pokemon=who, level=5, moves=usual)
    b.make(); assert b.until('waiting', lambda s: s['offering'])['offering']['pokemon'] == 'Haunter'
    b.choose(opponent='sabrina', level=50); assert b.until('waiting', lambda s: s['waiting'] == 'SABRINA')
    return 'refused: %d requests, such as: %s | suggested moves work for all 150 Pokemon' % (len(bad) + 28, ' | '.join(sorted(set(bad))[:4]))


def battles(_):
    """A trainer, random teams and the own team, chosen on the page. Battles, reviews and a pulled cable."""
    p = Plugged(41); pico = p.game.pico; b = Browser(p.connect); out = []
    state = b.until('connected', lambda s: s['connected'] and s['opponent'])
    assert state['opponent']['name'] == 'PICO' and pico.team == lab.build_team(), 'the page changed the opponent by itself'
    b.choose(opponent='misty', level=30)
    state = b.until('misty', lambda s: s['opponent']['name'] == 'MISTY' and not s['waiting'])
    assert max(level for _, level in state['opponent']['team']) == 30 and p.game.box.think == 40
    # A battle. Another opponent is chosen in the middle of it and has to wait
    p.pace = 0.001; fight = threading.Thread(target=lambda: out.append(p.battle())); fight.start()      # slow enough to step in
    state = b.until('a battle', lambda s: s['going'] and s['battle'] and len(s['battle']['turns']) > 1)
    assert  state['battle']['opponent'] == 'MISTY' and not state['battle']['over'] and state['battle']['result'] is None, state['battle']
    b.choose(opponent='random', size=3, level=50, difficulty='normal')
    b.make(); state = b.until('waiting', lambda s: s['waiting'] == 'RANDOM' and s['offering']); assert pico.trade_tx is None and not state['offer']; p.pace = 0.0001
    state = b.until('the end', lambda s: s['battle']['over'] and s['review']); fight.join()
    duel = p.game.box.duel; assert state['battle']['result'] == lab.result(duel) and len(state['battle']['turns']) == len(duel.log) + 1 and state['review']['choices']
    state = b.until('a random team', lambda s: s['opponent']['name'] == 'RANDOM' and not s['waiting'])
    assert state['opponent'] == dict(name='RANDOM', size=3, team=None), 'the team is no surprise'
    state = b.until('a Pokemon to trade', lambda s: not s['offering']); assert state['offer']['pokemon'] == 'Haunter' and pico.trade_tx and pico.team_tx != pico.trade_tx
    _, saved = b.get('/battles'); assert [x['id'] for x in saved] == [state['battle']['id']] and saved[0]['team'] == ['MONA', 'MONB', 'MONC'], saved      # as in the emulator's save
    status, old = b.get('/battle?id=' + saved[0]['id']); assert status == 200 and old['turns'] == state['battle']['turns'] and len(old['review']['choices']) == len(state['review']['choices'])
    # Two more, with a new team after each. In the last one the cable is pulled
    team = bytes(pico.team); out.append(p.battle())
    b.until('the next team', lambda s: s['review'] and s['battle']['opponent'] == 'RANDOM' and bytes(pico.team) != team)
    p.pace = 0.001; fight = threading.Thread(target=lambda: out.append(p.battle())); fight.start()      # slow enough to step in
    b.until('a battle', lambda s: s['going'] and s['battle'] and not s['battle']['over'] and len(s['battle']['turns']) > 2)
    p.pulled, p.pace = True, 0.0001
    state = b.until('no Pico', lambda s: not s['connected']); assert state['battle']['result'] == 'cut off' and 'unplugged' in state['problem'], (state['battle']['result'], state['problem'])
    b.choose(opponent=None); fight.join(); p.pulled = False
    state = b.until('own team', lambda s: s['connected'] and s['opponent']['name'] == 'PICO' and not s['waiting']); assert pico.team == lab.build_team()
    return 'on the page: %s, %d turns compared with the game' % (out, p.game.turns)


def on_the_pico(_):
    """The gauntlet and stored teams, chosen on the page."""
    p = Plugged(43); pico = p.game.pico; b = Browser(p.connect)
    b.choose(opponent='gauntlet', level=50, skill='easy')
    state = b.until('gauntlet', lambda s: s['gauntlet'] and s['gauntlet']['on'] and s['opponent']['name'] == 'BROCK' and not s['waiting'])
    assert state['gauntlet'] == dict(on=True, at=0, count=13, lost=0, done=0)
    out = p.battle()
    state = b.until('the next trainer', lambda s: s['review'] and s['battle']['opponent'] == 'BROCK' and s['gauntlet']['at'] + s['gauntlet']['lost'])
    assert state['opponent']['name'] == ['BROCK', 'MISTY'][state['gauntlet']['at']] and any('BROCK' in text for _, text in state['messages'])
    beaten = state['gauntlet']['at']
    # Chosen while the two sides swap their teams, it has to wait like in the battle after that
    went, on_byte = [], pico.on_byte
    def swapping(byte):
        if pico.busy and not went:
            went.append(1); b.choose(opponent='gauntlet', restart=True); p.turn.release(); time.sleep(1.5); p.turn.acquire()
        return on_byte(byte)
    pico.on_byte = swapping; fight = threading.Thread(target=p.battle); fight.start()
    b.until('waiting in the swap', lambda s: went and s['waiting'] == 'GAUNTLET' and not s['working']); fight.join()
    b.until('from the start', lambda s: not s['waiting'] and s['gauntlet'] == dict(on=True, at=0, count=13, lost=0, done=0))
    b.choose(opponent='stored'); state = b.until('none stored', lambda s: any('No teams are stored' in text for _, text in s['messages'])); assert state['gauntlet']['on']
    b.choose(opponent='random', difficulty='hard', store=30, level=50); b.until('stored teams', lambda s: s['opponent']['name'] == 'RANDOM' and not s['gauntlet']['on'] and not s['waiting'], 60)
    # A second program finds the Pico as it is
    b.choose(opponent='gauntlet'); state = b.until('gauntlet', lambda s: s['gauntlet']['on'] and not s['waiting']); before = bytes(pico.team), p.game.box.think
    again = Browser(p.connect).until('the same', lambda s: s['gauntlet'] and s['gauntlet']['on'] and s['messages']); assert (bytes(pico.team), p.game.box.think) == before and again['gauntlet'] == state['gauntlet']
    return 'gauntlet on the page: %s against Brock, then %d of 13 beaten. Stored teams, and back to the gauntlet' % (out, beaten)


def trades(_):
    """Pokemon made on the page, traded on the Game Boy: what the page shows, and what arrives."""
    p = Room(); s, pico = p.s, p.pico; b = Browser(p.connect); have = lambda: [[trade_test.text(m['nick']), m['mon'][33]] for m in s.party()]
    see = lambda what, wanted: p.wait(b.until, what, wanted)
    make = lambda who, **more: p.wait(lambda: b.make(pokemon=who, **more) or True)
    state = see('nothing', lambda s: s['trade']); assert not state['trade']['loaded'] and state['offer'] is None and state['trade']['done'] == []
    make('Haunter', dvs='shiny', training='light', trainer='ASH')
    state = see('Haunter', lambda s: s['offer'] and s['trade']['loaded'] and not s['offering']); assert state['offer']['dvs'] == [15, 10, 10, 10] and state['offer']['training'] == 'light' and not state['offer']['impossible']
    haunter, last, swaps, on_byte = ui.pico_link.OFFER.read_bytes(), [], [], pico.on_byte
    def watched(byte):
        was = pico.busy; reply = on_byte(byte)
        if pico.busy and not was: swaps.append(last[-2:])
        last.append(byte); return reply
    pico.on_byte = watched
    trade_test.enter_trade_center(s); trade_test.sit(s); before = have()
    state = see('the parties', lambda s: s['trade']['shown']); assert state['trade']['party'] == before and state['trade']['shown'] == state['offer'], state['trade']
    # Another one, while the Game Boy shows the first: that one is still what you get
    make('Kadabra', level=9, moves=['Surf', 'Splash']); state = see('Kadabra', lambda s: s['offer']['pokemon'] == 'Kadabra')
    assert state['trade']['shown']['pokemon'] == 'Haunter' and 'level 9' in state['offer']['impossible'], state['offer']
    trade_test.pick_and_trade(s, 1); suite.done(s)
    state = see('a trade', lambda s: s['trade']['done'] and s['trade']['shown']); got = s.party()[-1]
    assert state['trade']['done'][0][1:] == [before[1], ['GENGAR', 40]] == [before[1], have()[-1]] and state['trade']['party'] == have() and state['trade']['shown']['pokemon'] == 'Kadabra', state['trade']
    same = lambda mon, block: (mon['mon'][8:29], mon['mon'][33], mon['ot']) == (block[19:63][8:29], block[19:63][33], block[:11]); assert same(got, haunter), 'not the Haunter we made'
    # Saying no at the end changes nothing. Then the trade, with a new Pokemon made in the middle of it, which has to wait
    trade_test.pick_and_trade(s, 0, accept=False); s.until('canceled', frames=900); s.run(160); s.until('CANCEL')
    state = see('no trade', lambda s: 'declined' in s['trade']['message']); assert state['trade']['party'] == have() and state['trade']['count'] == 1 and state['trade']['shown']['pokemon'] == 'Kadabra'
    before = have(); s.press(trade_test.A, 4, 20); s.until('STATS'); s.press(trade_test.RIGHT, 4, 10); s.press(trade_test.A, 4, 10); s.until('will', frames=900)
    see('chosen', lambda s: 'confirm' in s['trade']['message']); make('Mew', level=100, dvs=[1, 2, 3, 4], moves=['Transform'], training='full'); s.run(300)
    state = see('waiting', lambda s: s['offering']); assert state['offer']['pokemon'] == 'Kadabra' and pico.message == state['trade']['message']
    s.press(trade_test.A, 6, 10); s.until('be traded', frames=600); s.run(40); s.press(trade_test.A, 4, 30); suite.done(s)
    state = see('Mew', lambda s: s['offer']['pokemon'] == 'Mew' and len(s['trade']['done']) == 2); assert state['trade']['done'][1][1:] == [before[0], ['ALAKAZAM', 9]] and have()[-1] == ['ALAKAZAM', 9]
    # Before the parties are swapped the game sends two zeros, and after a zero the real Pico leaves the USB alone
    assert swaps == [[0, 0]] * 3, swaps
    # The page finds it again after the cable was out, and takes a new one meanwhile
    p.pulled = True; see('no Pico', lambda s: not s['connected']); make('Machoke', level=30); assert see('waiting', lambda s: s['offering'])['offer']['pokemon'] == 'Mew'
    p.pulled = False; see('Machoke', lambda s: s['connected'] and s['offer']['pokemon'] == 'Machoke' and not s['offering'])
    return 'trades on the page: %s' % ', '.join('%s for %s' % (gave[0], got[0]) for _, gave, got in state['trade']['done'])


def unseen(_):
    """Without the engine for this computer: opponents can be chosen, but nothing is shown."""
    p = Plugged(42); real = ui.Match
    def no_engine(ask): raise SystemExit('To watch battles, first build the engine')
    ui.Match = type('NoMatch', (), {'__new__': lambda cls, ask: no_engine(ask)})
    b = Browser(p.connect); b.choose(opponent='random', size=2, level=40)
    b.until('a team', lambda s: not s['watching'] and s['opponent']['name'] == 'RANDOM' and not s['waiting']); team = bytes(p.game.pico.team)
    out = p.battle(); state = b.until('the next team', lambda s: bytes(p.game.pico.team) != team and not s['going']); ui.Match = real
    assert state['battle'] is None and len(party_of(p.game.pico.team)) == 2
    return 'without the engine: %s, and a new team after it' % out


def call(f):
    try: return f(0)
    except Exception: return 'FAIL %s: %s' % (f.__name__, traceback.format_exc(limit=-3))


if __name__ == '__main__':
    with multiprocessing.Pool(5) as p:
        for r in p.imap(call, (refused, battles, on_the_pico, trades, unseen)): print(r)
