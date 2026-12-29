"""The Pico's whole program in the emulator while a phone and a computer keep it busy: nothing may reach the Game Boy late."""
import json, multiprocessing, threading, time, traceback, urllib.error
import box_test, lab, session_test, suite, sync_test, trade_test, trading
from gen1_duel import party_of
from whole_pico import Radio, Whole
from ui_test import CREW

PATIENT = dict(use='own', own=['Kanto Lab', 'secret2345'], home=None)


def pester(whole, stop, seen):
    """A phone that never leaves the Pico alone, and a second one that keeps loading the page."""
    def ask():
        while not stop.is_set():
            status, body, _ = whole.get('/ask', ['STATUS', 'GAME', 'PARTIES', 'OURS', 'OFFER']); assert status == 200, body
            seen.append(json.loads(body)); time.sleep(0.003)
    def load():
        while not stop.is_set():
            _, start, _ = whole.get('/'); version = start.decode().split("version = '")[1][:8]
            status, body, _ = whole.get('/page?%s-0' % version); assert status == 200; seen.append('page'); time.sleep(0.003)
    for f in (ask, load): threading.Thread(target=f, daemon=True).start()


def battle(_):
    g = box_test.game(51, CREW); g.usb = None
    w = Whole(g.s, g.pico, g.box, wifi=PATIENT); g.usb = w.ask; g.box.catch_up = lambda: w.turn(5)
    assert json.loads(w.ask('WIFI'))['use'] == 'own' and w.ask('THINK 300') and w.ask('OURS') == g.pico.team.hex()
    stop, seen = threading.Event(), []; pester(w, stop, seen)
    out = [g.play()]; session_test.again(g); out.append(g.play()); stop.set()
    asked = [x for x in seen if x != 'page']; ends = asked[-1]
    assert g.s.late == 0 and w.exposed == 0, (g.s.late, w.exposed)
    assert w.most == 1, 'too much at once: %d' % w.most
    assert len(asked) > 50 and 'page' in seen and all(a.startswith('OK') for x in asked for a in x), (len(asked), len(seen))
    assert ends[1].split()[1] == '2' and bytes.fromhex(ends[2][3:]) == bytes(g.pico.rx[:g.pico.count]), ends[1]
    return 'battles: %s, %d turns compared, %d answers to a phone and %d parts of the page meanwhile. Wi-Fi waited %d times, %d ms at most' % (
        out, g.turns, len(asked), len(seen) - len(asked), len(w.offs), max(w.offs))


def trade(_):
    p = trade_test.gt.Trade(); s = trade_test.to_counter(trade_test.Sim(trade_test.pokecenter_save(), p))
    from pico_main import Box
    w = Whole(s, p, Box(p), wifi=PATIENT); first, second = (trading.build(**{**trading.FIRST, 'number': 1, 'pokemon': who}) for who in ('Haunter', 'Kadabra'))
    assert w.ask('LOAD ' + first.hex()) == 'loaded' and w.ask('OFFER') == first.hex()
    stop, seen = threading.Event(), []; pester(w, stop, seen)
    trade_test.enter_trade_center(s); trade_test.sit(s); trade_test.pick_and_trade(s, 0); suite.done(s)
    status, body, _ = w.meanwhile(w.get, '/ask', ['LOAD ' + second.hex(), 'OFFER']); assert json.loads(body) == ['OK loaded', 'OK ' + second.hex()], body
    trade_test.pick_and_trade(s, 0); suite.done(s); stop.set(); names = [trade_test.text(m['nick']) for m in s.party()]
    assert names[-1] == 'GENGAR' and p.trades == 2 and s.late == 0 and w.exposed == 0 and w.most == 1, (names, p.trades, s.late, w.exposed)
    return 'trades: %s, %d answers meanwhile. Wi-Fi waited %d times, %d ms at most' % (names, len(seen), len(w.offs), max(w.offs))


def thinking(_):
    """Everybody takes their time, and all the while a phone gets its answers: the interrupts may not stay off."""
    g = box_test.game(52, CREW, think=300); g.usb = None
    w = Whole(g.s, g.pico, g.box, wifi=PATIENT); g.usb = w.ask; g.box.catch_up = lambda: w.turn(5)
    stop, seen = threading.Event(), []; pester(w, stop, seen); menu, choose, held, since, gaps = g.menu, g.pico.choose, [], [None], [0, 0]
    def slow_player():                          # 5 seconds at every menu of the first three turns
        if len(g.box.duel.log) < 3 and g.wants_for != len(g.box.duel.log): before = len(seen); g.s.run(300); gaps[0] += 1; assert len(seen) > before + 3, 'no answers while the player thinks'
        return menu()
    g.menu = slow_player
    def slow_ai(*choice): held.append((g.s.frames + 480 if len(g.box.duel.log) < 4 else 0, choice))
    g.pico.choose, work = slow_ai, g.box.work
    def late():
        if held and g.s.frames >= held[0][0]: gaps[1] += 1; choose(*held.pop()[1])
        return work()
    g.box.work = late; out = g.play(); stop.set()
    assert g.s.late == 0 and w.exposed == 0 and gaps[0] >= 2 and gaps[1] > 3 and max(w.offs) < 2000, (g.s.late, w.exposed, gaps, max(w.offs))
    return 'slow players: %s, Wi-Fi waited %d times, %d ms at most' % (out, len(w.offs), max(w.offs))


def at_the_table(_):
    """The same in the Trade Center: a minute at the table, and half a minute before the last question."""
    p = trade_test.gt.Trade(); s = trade_test.to_counter(trade_test.Sim(trade_test.pokecenter_save(), p))
    from pico_main import Box
    w = Whole(s, p, Box(p), wifi=PATIENT); w.ask('LOAD ' + trading.build(**{**trading.FIRST, 'number': 1}).hex())
    stop, seen = threading.Event(), []; pester(w, stop, seen); counts = []
    def wait(frames): before = len(seen); s.run(frames); counts.append(len(seen) - before)
    wait(600); trade_test.enter_trade_center(s); wait(600); trade_test.sit(s); wait(3600)
    s.press(trade_test.A, 4, 20); s.until('STATS'); wait(300); s.press(trade_test.RIGHT, 4, 10); s.press(trade_test.A, 4, 10); s.until('will', frames=900); wait(1800)
    s.press(trade_test.A, 6, 10); s.until('be traded', frames=600); s.run(40); wait(600); s.press(trade_test.A, 4, 30); suite.done(s); stop.set()
    assert p.trades == 1 and s.late == 0 and w.exposed == 0 and min(counts) > 5 and max(w.offs) < 2000, (p.trades, s.late, w.exposed, counts, max(w.offs))
    return 'slow at the table: traded, Wi-Fi waited %d times, %d ms at most. Answers in each pause: %s' % (len(w.offs), max(w.offs), counts)


def quiet_pico(**wifi):
    """A Pico without a Game Boy"""
    from pico_main import Box
    p = trade_test.gt.Trade(); s = trade_test.Sim(trade_test.pokecenter_save(), p)
    return Whole(s, p, Box(p), wifi=wifi or PATIENT)


def strangers(_):
    """What the web server must not do, and what must not stop it."""
    import socket
    w = quiet_pico(); get = lambda *a, **k: w.meanwhile(w.get, *a, **k)
    ok = lambda: json.loads(get('/ask', ['STATUS'])[1])[0].startswith('OK'); assert ok()
    assert get('/', Host='evil.example')[0] == get('/ask', ['STATUS'], Host='evil.example')[0] == get('/ask', ['STATUS'], Host='')[0] == 403
    assert get('/', Host='kantolab.local')[0] == get('/', Host='KantoLab')[0] == 200
    assert get('/ask', ['STATUS'], Content_Type='text/plain')[0] == get('/ask', ['STATUS'], Content_Type='application/x-www-form-urlencoded')[0] == 403
    assert [get(x)[0] for x in ('/nothing', '/wifi.json', '/../wifi.json', '/ask', '/page', '/page?x-0')] == [404] * 6
    _, start, more = get('/'); version = start.decode().split("version = '")[1][:8]; assert "default-src 'none'" in more['Content-Security-Policy'] and len(start) < 2600, len(start)
    parts = int(start.decode().split('count = ')[1].split(',')[0]); page = b''.join(get('/page?%s-%d' % (version, i))[1] for i in range(parts)); assert page == open('page.gz', 'rb').read()
    assert get('/page?%s-%d' % (version, parts))[0] == get('/page?%s--1' % version)[0] == 404 and get('/page?%s-x' % version)[0] == 400
    # Commands that are not for Wi-Fi, and nonsense. Nothing secret comes out
    answers = json.loads(get('/ask', ['WIFI', 'WIFI {"use": "off"}', 'WIRES', '', ' WIFI', 'wifi', 'LOAD xx', 'LOAD', 'TEAM 00', 'THINK x', 'STORE 0 zz', 'GAUNTLET x', 'STOCK a b'])[1])
    assert all(a.startswith('ERR') for a in answers) and json.load(open('wifi.json')) == PATIENT and PATIENT['own'][1] not in str(answers), answers
    for sent in (b'{', b'5', b'[5]', b'null', b'[null]', b'\xff\xfe', b'"STATUS"'): status, body, _ = get('/ask', sent); assert status in (200, 400) and b'OK' not in body, (sent, status, body)
    # Broken, endless and silent connections. Afterwards everything still works
    def raw(data, close=True):
        s = socket.create_connection(('127.0.0.1', w.port)); s.sendall(data)
        if close: s.close()
        return s
    for data in (b'', b'\r\n\r\n', b'GET', b'GET / HTTP/1.1\r\n', b'x' * 3000, b'\x16\x03\x01' + bytes(200), b'POST /ask HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: -5\r\n\r\n', b'POST /ask HTTP/1.1\r\nContent-Length: x\r\n\r\n'):
        raw(data)
        for _ in range(20): w.idle()
        assert ok(), data
    try: get('/ask', ['STATUS ' + 'x' * 5000]); assert False, 'too long, but answered'
    except (OSError, urllib.error.URLError): pass
    silent = []
    for _ in range(12): silent.append(raw(b'', False)); w.idle(); w.idle()
    assert ok() and len(w.web.guests) <= 3
    find, w.web.find = w.web.find, lambda *a: [][0]; assert get('/')[0] == 400; w.web.find = find; hear = w.web.hear        # trouble in the web server itself
    def trouble(guest): w.web.hear = hear; raise MemoryError
    w.web.hear = trouble
    try: get('/'); assert False, 'an answer without memory'
    except (OSError, urllib.error.URLError): pass
    assert ok() and not w.failed
    w.idle(6000); w.meanwhile(time.sleep, 0.05); assert not w.web.guests and ok(); [s.close() for s in silent]
    return 'strangers: refused, and the page still works. %d parts of the page' % parts


def settings(_):
    """The Wi-Fi settings, which only a computer on the USB cable can change."""
    import os
    from whole_pico import Radio
    w = quiet_pico(); own = Radio.made[-1]; now = json.loads(w.ask('WIFI')); assert own.settings['ssid'] == 'Kanto Lab' and own.settings['security'] == 0x400004 and now == dict(use='own', now='own', own=PATIENT['own'], address='127.0.0.1', home=None, **{'in': True}), now
    for wrong in ({}, dict(use='x'), dict(use='home'), dict(use='home', name='', password='12345678'), dict(use='home', name='x' * 33, password='12345678'), dict(use='home', name='x', password='short'), dict(use='own', name='x', password='')):
        try: w.ask('WIFI ' + json.dumps(wrong)); assert False, wrong
        except ValueError as e: assert str(e), wrong
    assert not w.restarted and json.load(open('wifi.json')) == PATIENT
    answer = json.loads(w.ask('WIFI ' + json.dumps(dict(use='home', name='Caf\u00e9 5', password='not-a-real-one')))); assert answer['use'] == 'home' and answer['home'] == 'Caf\u00e9 5' and 'not-a-real-one' not in str(answer)
    for _ in range(3000):
        if w.restarted: break
        w.idle()
    kept = json.load(open('wifi.json')); assert w.restarted and kept == dict(use='home', own=PATIENT['own'], home=['Caf\u00e9 5', 'not-a-real-one']), kept
    # The next starts: at home, then where that network is not there
    import wifi; clock = [0]; wifi.ticks_ms = lambda: clock[0]
    r = wifi.Wifi(); assert r.net.kind == 'home' and r.net.settings['ssid'] == 'Caf\u00e9 5' and json.loads(r.status())['in'] and r.names()[0] == '127.0.0.1'
    clock[0] = 90000; r.work(); assert r.use == 'home'; r.net.joined = False; clock[0] = 200000; r.work(); assert r.use == 'home' and r.net.joined, 'it was in, so it only tries again'
    Radio.at_home = False; r = wifi.Wifi(); start = clock[0]; assert not json.loads(r.status())['in'] and r.address() == '0.0.0.0'
    while r.use == 'home': clock[0] += 500; r.work()
    assert 40000 < clock[0] - start < 42000 and r.net.kind == 'own' and r.net.on and json.loads(r.status())['now'] == 'own' and json.load(open('wifi.json'))['use'] == 'home'
    r.change(dict(use='off')); r = wifi.Wifi(); assert r.net is None and json.loads(r.status())['address'] == '0.0.0.0'
    os.remove('wifi.json'); a = wifi.read(); os.remove('wifi.json'); b = wifi.read(); assert a['own'][1] != b['own'][1] and len(a['own'][1]) == 10 and a == {**b, 'own': a['own']} and wifi.read() == b
    return 'Wi-Fi settings: own network, home, home that is not there after %d s, off' % ((clock[0] - start) / 1000)


def steady(_):
    """A Game Boy that never leaves a pause, and nobody else there: the Pico still has to clean up its memory in time."""
    w = quiet_pico(); w.idle(500); start = w.ticks_ms(); w.dirty = 0
    while w.ticks_ms() - start < 60000: w.wires.heard.append(1); w.turn(1); w.idle(8); w.idle(8)
    assert w.dirty < 1100 and w.pico.message.startswith('Game Boy found'), (w.dirty, w.pico.message)
    return 'a minute without a pause: %d ms between two clean-ups at most' % w.dirty


def call(f):
    try: return f(0)
    except Exception: return 'FAIL %s: %s' % (f.__name__, traceback.format_exc(limit=-4))


if __name__ == '__main__':
    with multiprocessing.Pool(7, maxtasksperchild=1) as p:      # one Pico in each process
        for r in p.imap(call, (battle, trade, thinking, at_the_table, steady, strangers, settings)): print(r)
