"""Kanto Lab as a web page: choose who the Pico plays as, watch the battles, look back at them, and trade.

    python3 kanto_lab_UI.py                 opens the page in your browser
    python3 kanto_lab_UI.py --no-browser    only starts it, for example for a box with its own screen

For battles it does the same as battle/play.py, with the same code (battle/lab.py). Trades are in battle/trading.py.
Only one program can use the Pico at a time.
The page itself is kanto_lab_UI.html. Only this computer can open it. Stop it with Ctrl-C at any time, even during a
battle: the Pico plays by itself.
"""
import argparse, functools, http.server, json, pathlib, random, socketserver, sys, threading, time, types
import urllib.parse, webbrowser

HERE = pathlib.Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE / 'battle')]
import lab
import legal
import pico_link
import trading
from battle_link import Engine, Match
from gen1_duel import party_of
from gen1_trade import NAME_LEN
from opponents import DIFFICULTIES, ELITE_FOUR, GAUNTLET, SKILLS, STATS, TEAMS, TRAINERS, lowest_level

PORT = 8151
PAGE = HERE / 'kanto_lab_UI.html'
NEWS = 30                                       # how many messages the page can show
WINS = dict(easy=99, normal=80, hard=50, expert=25, champion=15)       # of 100 battles for a strong player, see README.md
PATIENCE = 20                                   # seconds the page waits for news before it asks again
SETTINGS = dict(opponent=None, level=None, size=None, difficulty=None, team=None, skill=None, stats=None, store=None,
                latest=False, restart=False)
ALLOWED = dict(opponent=[*TRAINERS, 'random', 'stored', 'gauntlet'], difficulty=DIFFICULTIES, team=TEAMS, skill=SKILLS,
               stats=STATS)
OLD_PAGE = 'the page and the program do not fit together. Reload the page'
ADVICE = {                                      # when the Pico refuses a command
    'unknown command': 'The Pico has an older version of the program. Copy the new one to it, see README.md.',
    'no teams are stored': 'No teams are stored on the Pico yet. Choose Random teams, and tick the box to keep them there.',
}

# In the Trade Center, as the Pico says it
SWAPPED, DECLINED = 'parties swapped, choose a Pokemon on the Game Boy', 'trade declined on the Game Boy'
AGREED = 'Pokemon chosen, confirm the trade', 'trading'


def settings(sent):
    """What the page sent, as lab.choose() wants it. A ValueError if it makes no sense."""
    if not isinstance(sent, dict) or set(sent) - set(SETTINGS):
        raise ValueError(OLD_PAGE)
    args = types.SimpleNamespace(**{**SETTINGS, **sent})
    for name, choices in ALLOWED.items():
        if getattr(args, name) is not None and getattr(args, name) not in choices:
            raise ValueError('there is no %s called %s' % (name, getattr(args, name)))
    for name in ('level', 'size', 'store'):
        if getattr(args, name) is not None and type(getattr(args, name)) is not int:
            raise ValueError('the %s has to be a number' % name)
    lab.check(args)
    if args.level and args.opponent != 'gauntlet':
        team = TRAINERS[args.opponent][1] if args.opponent in TRAINERS else None if args.opponent else lab.own_team()[1]
        if team and args.level < lowest_level(team):
            raise ValueError('the lowest level for this team is %d' % lowest_level(team))
    return args


class Lab:
    """Everything the page shows. One thread talks to the Pico, and the others answer the browser."""

    def __init__(self, connect=pico_link.Pico):
        self.connect, self.news = connect, threading.Condition()
        self.state = dict(version=0, connected=False, problem=None, opponent=None, gauntlet=None, waiting=None, working=False,
                          going=False, messages=[], battle=None, review=None, watching=True,
                          offer=None, offering=None, not_taken=None, trade=None)
        self.args = None                        # an opponent chosen on the page, that we have not prepared yet
        self.change = None                      # what lab.choose() made of it
        self.block = None                       # a Pokemon to trade, made on the page, that the Pico does not have yet
        self.party, self.count, self.traded, self.next_look = None, 0, [], 0       # in the Trade Center
        self.wake = threading.Event()

    # The other threads use these

    def set(self, **parts):
        with self.news:
            if any(self.state[k] != v for k, v in parts.items()):
                self.state.update(parts, version=self.state['version'] + 1)
                self.news.notify_all()

    def say(self, message):
        with self.news:
            self.set(messages=(self.state['messages'] + [[time.strftime('%H:%M'), str(message)]])[-NEWS:])

    def look(self, seen):
        """The state, as soon as it is another one than the page has seen."""
        with self.news:
            self.news.wait_for(lambda: self.state['version'] != seen, PATIENCE)
            return dict(self.state)

    def choose(self, sent):
        self.args = args = settings(sent)
        self.set(waiting=lab.own_team()[0] if args.opponent is None else args.opponent.upper())
        self.wake.set()

    def offer(self, sent):
        if not isinstance(sent, dict) or set(sent) != set(trading.FIRST):
            raise ValueError(OLD_PAGE)
        self.block = block = trading.build(**sent)
        self.set(offering=trading.read(block), not_taken=None)
        self.wake.set()

    # The rest is for the thread with the Pico

    def run(self):
        while True:
            try:
                with self.connect() as pico:
                    self.set(connected=True, problem=None)
                    self.talk(pico.ask)
            except Exception as e:              # whatever it is, the page has to stay alive and show it
                problem = str(e) if isinstance(e, ConnectionError) else 'something went wrong (%s: %s)' % (type(e).__name__, e)
                self.cut_off()
                self.set(connected=False, problem=problem, going=False)
            self.wake.clear()
            self.wake.wait(3)                   # or until somebody chooses an opponent

    def talk(self, ask):
        try:
            match = Match(ask)
        except SystemExit:                      # no engine for this computer: choose opponents, but watch nothing
            match = Unseen(ask)
        self.set(watching=isinstance(match, Match))
        self.look_at_pico(ask)
        self.set(offer=trading.offered(ask))
        self.look_at_trade(ask)
        if self.change is None and self.state['gauntlet'] and self.state['gauntlet']['on']:
            self.change = lab.gauntlet(say=self.say)        # it goes on, and we only say how
        if self.change:
            self.bring(ask, True)
        while True:
            try:
                for what, path in (lab.follow if self.state['watching'] else unseen)(match, lambda: self.between(ask, match)):
                    if path:
                        self.show(match, path, what)
                    if what == 'over':
                        if self.change:
                            self.bring(ask, False)
                        if path:
                            threading.Thread(target=self.review, args=(path,), daemon=True).start()
            except ValueError as e:             # nothing to show for this battle. The Pico plays on
                self.say('Cannot follow this battle: %s.' % e)

    def between(self, ask, match):
        """Called between two looks at the battle."""
        time.sleep(0.05)
        self.set(going=match.going)
        if match.duel and not match.duel.over and not match.going:
            self.cut_off()
        if not match.going and (self.block or time.monotonic() > self.next_look):
            self.look_at_trade(ask)
            if self.block and self.state['trade']['message'] not in AGREED:
                self.bring_offer(ask)
        if self.args:
            args, self.args = self.args, None
            self.set(working=True)
            try:
                self.change = lab.choose(args, self.say)
                self.bring(ask, True)
            except (ValueError, SystemExit) as e:
                self.refused(e)
            finally:
                self.set(working=False)
        elif self.state['waiting'] and self.change and not match.going:
            self.bring(ask, True)

    def cut_off(self):
        """The battle on the page has stopped before its end."""
        battle = self.state['battle']
        if battle and not battle['over']:
            self.set(battle={**battle, 'over': True, 'result': 'cut off'})

    def bring(self, ask, first):
        """The next opponent."""
        try:
            done = self.change(ask, first)
        except ValueError as e:
            return self.refused(e)
        if not self.args:                       # nobody has chosen another one in the meantime
            self.set(waiting=None if done else self.state['waiting'] or 'the next opponent')
        self.look_at_pico(ask)

    def refused(self, e):
        text = ADVICE.get(str(e), str(e))
        self.say(text[:1].upper() + text[1:])
        self.change = None
        if not self.args:
            self.set(waiting=None)

    def look_at_pico(self, ask):
        """Who is on the Pico?"""
        block, opponent, place = bytes.fromhex(ask('OURS')), None, None
        if block:
            name, party = lab.trainer_name(block), party_of(block)
            team = [[lab.BY_NUMBER.get(mon[0], '?'), mon[33]] for mon in party]
            opponent = dict(name=name, size=len(party), team=None if name == 'RANDOM' else team)    # a surprise
        try:
            on, at, count, lost, done = [int(x) for x in ask('GAUNTLET').split()[:5]]
            place = dict(on=bool(on), at=at, count=count, lost=lost, done=done)
        except ValueError:                      # none is stored, or the Pico has an older program
            pass
        self.set(opponent=opponent, gauntlet=place)

    def look_at_trade(self, ask):
        """What the Pico says about trades. There is no news about them during a battle."""
        loaded, count, message = ask('STATUS').split(' ', 2)
        before, now = self.state['trade'], dict(loaded=loaded == '1', count=int(count), message=message)
        if message != SWAPPED:
            shown = before and before['shown'] if message in (*AGREED, DECLINED) else None
        elif before and {**before, **now} == before:
            shown = before['shown']
        else:                                   # the Game Boy has just sent its party, before the first trade or after one
            shown = trading.offered(ask)        # it may have got another one over Wi-Fi
            self.set(offer=shown)
            try:
                party = trading.Party(bytes.fromhex(ask('PARTIES')))
                done = self.party and self.party.trade(party)
                if done and self.count == int(count) - 1:
                    self.traded = (self.traded + [[time.strftime('%H:%M'), *done]])[-NEWS:]
                self.party, self.count = party, int(count)
            except ValueError:                  # not all of it has arrived. The trade itself does not need us
                self.party = None
        # shown: what the Game Boy got from us. If that is not our offer any more, the player has to sit down again
        self.set(trade=dict(now, shown=shown, party=self.party.names() if shown and self.party else None, done=self.traded))
        self.next_look = time.monotonic() + 0.3

    def bring_offer(self, ask):
        block = self.block
        try:
            pico_link.send(block[NAME_LEN:], block[:NAME_LEN], ask)
            self.set(offer=trading.read(block))
        except ValueError as e:
            self.set(not_taken=str(e))
        if self.block is block:                 # nobody has made another one in the meantime
            self.block = None
            self.set(offering=None)

    def show(self, match, path, what):
        over = match.duel.over
        self.set(battle=dict(id=path.stem, you=lab.trainer_name(match.theirs), opponent=lab.trainer_name(match.block),
                             turns=turns_for_page(lab.told(match)), over=over, result=lab.result(match.duel) if over else None,
                             notes=lab.impossible(match.theirs)),
                 **(dict(review=None) if what == 'start' else {}))

    def review(self, path):
        try:
            look = look_back(path, path.stat().st_mtime_ns)
        except (OSError, ValueError, SystemExit) as e:
            return self.say(e)
        if self.state['battle']['id'] == path.stem:
            self.set(review=look)


class Unseen:
    """Takes the place of Match when the engine is not built for this computer. It only sees when a battle ends."""
    duel = None

    def __init__(self, ask):
        self.ask, self.going = ask, False

    def poll(self):
        before, self.going = self.going, self.ask('GAME').split(' ')[1] == '1'
        return before and not self.going


def unseen(match, wait):
    while True:
        wait()
        if match.poll():
            yield 'over', None


# Saved battles

def turns_for_page(turns):
    return [dict(did=t.did, out=[f._asdict() for f in t.out], left=t.left) for t in turns]


@functools.lru_cache(200)
def look_back(path, changed):
    """The chances in a saved battle. That is about half a second of work, so it is only done again if the file changed."""
    look = lab.look_back(Engine(), *lab.read_battle(path)[1])
    return dict(choices=[c._asdict() for c in look.choices], ran=look.ran, luck=look.luck)


@functools.lru_cache(1000)
def headline(path, changed):
    result, (_, theirs, ours, swaps) = lab.read_battle(path)
    return dict(id=path.stem, you=lab.trainer_name(theirs), opponent=lab.trainer_name(ours), result=result,
                team=[lab.nickname(theirs, i) for i in range(len(party_of(theirs)))])


def saved_battles():
    found = []
    for path in lab.saved_battles():
        try:
            found.append(headline(path, path.stat().st_mtime_ns))
        except (OSError, ValueError, IndexError):
            pass                                # not a battle, or not a complete one
    return found


def saved_battle(name):
    path = next((p for p in lab.saved_battles() if p.stem == name), None)       # only what is in the folder
    if not path:
        raise ValueError('this battle is not saved')
    battle, changed = lab.read_battle(path)[1], path.stat().st_mtime_ns
    return dict(headline(path, changed), turns=turns_for_page(lab.story(Engine(), *battle)[1]),
                review=look_back(path, changed), over=True, notes=lab.impossible(battle[1]))


# What there is to choose from

@functools.lru_cache(None)
def pokemon():
    """[name, lowest level] of all that can be on our team. Ditto cannot, because Transform is not for us."""
    names = sorted(lab.table('species_to_cr_type_growth_base_stats.json'))
    return [[name, legal.lowest(name)] for name in names if name in legal.DATA and moves(name, 100)[0]]


@functools.lru_cache(1000)
def moves(name, level):
    """What it can know at this level. Some of these do not go together, which own_team() finds out."""
    if name not in legal.DATA or not 2 <= level <= 100:
        raise ValueError('there is no such Pokemon')
    return sorted(m for m in legal.OURS if legal.can_know(name, level, [m])), legal.fit(name, level)


def options():
    size, level = lab.last_player()
    try:
        name, team = lab.own_team()
    except ValueError:                          # the page can make a new one
        name, team = lab.NAME, lab.TEAM
    return dict(trainers=[dict(id=who, skill=skill, team=[mon[:2] for mon in team], lowest=lowest_level(team))
                          for who, (skill, team) in TRAINERS.items()],
                difficulties=DIFFICULTIES, wins=WINS, teams=TEAMS, skills=list(SKILLS), stats=STATS, gauntlet=GAUNTLET, four=ELITE_FOUR,
                pokemon=pokemon(), own=dict(name=name, team=team), last=dict(size=size, level=level),
                store=[lab.team_store.TEAMS, lab.team_store.BEST],
                trade=dict(pokemon=sorted(legal.DATA), moves=trading.MOVES,
                           training=list(trading.TRAINING), first={**trading.FIRST, 'number': random.randint(1, 65535)}))


# The web server

class Page(http.server.BaseHTTPRequestHandler):
    lab = None

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        ask = dict(urllib.parse.parse_qsl(url.query))
        if url.path == '/':
            return self.send(PAGE.read_bytes(), 'text/html; charset=utf-8')
        self.answer({'/state': lambda: self.lab.look(int(ask.get('seen', -1))),
                     '/options': options,
                     '/moves': lambda: moves(ask.get('pokemon'), int(ask.get('level', 0))),
                     '/trade-moves': lambda: trading.moves(ask.get('pokemon'), int(ask.get('level', 0))),
                     '/battles': saved_battles,
                     '/battle': lambda: saved_battle(ask.get('id'))}.get(url.path))

    def do_POST(self):
        def read():
            return json.loads(self.rfile.read(min(int(self.headers.get('Content-Length', 0)), 10000)))

        def own():
            sent = read()
            lab.save_own_team(str(sent['name']), [(str(who), int(level), [str(m) for m in known]) for who, level, known in sent['team']])
        self.answer({'/choose': lambda: self.lab.choose(read()), '/own': own,
                     '/trade': lambda: self.lab.offer(read())}.get(self.path), json_only=True)

    def answer(self, find, json_only=False):
        # Other web pages in the same browser must not get in: they cannot send JSON here, and not under our name
        if urllib.parse.urlsplit('//' + self.headers.get('Host', '')).hostname not in ('localhost', '127.0.0.1'):
            return self.send(b'{"error": "this page is only for this computer"}', status=403)
        if json_only and self.headers.get('Content-Type') != 'application/json':
            return self.send(b'{"error": "this is not from the page"}', status=403)
        if not find:
            return self.send(b'{"error": "there is nothing here"}', status=404)
        try:
            found, status = find(), 200
        except (ValueError, KeyError, TypeError, OSError, SystemExit) as e:
            found, status = dict(error=str(e)), 400
        self.send(json.dumps(found).encode(), status=status)

    def send(self, body, kind='application/json', status=200):
        self.send_response(status)
        for name, value in (('Content-Type', kind), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'),
                            ('X-Content-Type-Options', 'nosniff'), ('X-Frame-Options', 'DENY'),
                            ('Content-Security-Policy', "default-src 'none'; script-src 'unsafe-inline'; "
                             "style-src 'unsafe-inline'; img-src data:; connect-src 'self'")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def handle(self):
        try:
            super().handle()
        except ConnectionError:                 # the page was closed while it waited for news
            pass

    def log_message(self, *args):
        pass


class Server(http.server.ThreadingHTTPServer):
    def server_bind(self):                      # without looking up this computer's name, which can take seconds
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def serve(port=PORT, connect=pico_link.Pico):
    """Start everything. Returns the server, for serve_forever()."""
    page = type('Page', (Page,), dict(lab=Lab(connect)))
    server = Server(('127.0.0.1', port), page)
    threading.Thread(target=page.lab.run, daemon=True).start()
    return server


def main():
    p = argparse.ArgumentParser(description='Kanto Lab as a web page.')
    p.add_argument('--port', type=int, default=PORT, help='the number in its address (%d)' % PORT)
    p.add_argument('--no-browser', action='store_true', help='do not open the page')
    args = p.parse_args()
    address = 'http://localhost:%d' % args.port
    try:
        server = serve(args.port)
    except OSError as e:
        sys.exit('Cannot start on port %d: %s. Is Kanto Lab running already? Look at %s, or add --port %d.'
                 % (args.port, e.strerror, address, args.port + 1))
    print('Kanto Lab is on %s. Stop it with Ctrl-C.' % address)
    if not args.no_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped. The Pico plays on by itself.')


if __name__ == '__main__':
    main()
