"""All of the Pico's main.py in the emulator: its main loop, the USB cable, and the web server on a port of this computer.

pico_main.py only tests what the program answers. This also tests when it does what. The clock is the Game Boy's, and
the program gets a turn a few times between two bytes. Only the wires and the radio are not real.
"""
import collections, json, os, pathlib, queue, select, socket, struct, sys, tempfile, threading, time, types, urllib.error, urllib.request
import gbsim
from gbsim import L, PROJ, T_PER_US
from pico_main import main
from mac_engine import Engine

SLICE = int(4000 * T_PER_US)                    # look after the Pico every 4 ms at least
TURNS = 3                                       # times through its main loop each time


class Poll:
    """select.poll() as MicroPython has it: it gives back the objects, not their numbers"""
    def __init__(self): self.known = {}
    def register(self, thing, mask): self.known[thing] = mask
    def unregister(self, thing): del self.known[thing]
    def ipoll(self, _):
        p = REAL_POLL(); found = []
        for thing in self.known:
            if isinstance(thing, Usb):
                if thing.waiting: found.append((thing, 1))
            else: p.register(thing, select.POLLIN)
        ready = {n for n, _ in p.poll(0)}
        return found + [(x, 1) for x in self.known if not isinstance(x, Usb) and x.fileno() in ready]


class Usb:
    """sys.stdin on the Pico"""
    def __init__(self): self.waiting, self.buffer = collections.deque(), self
    def readinto(self, char): char[0] = self.waiting.popleft()


class Wires:
    """rp2.StateMachine: the bytes, not the bits"""
    def __init__(self, whole): self.whole, self.heard, self.say = whole, collections.deque(), collections.deque()
    def rx_fifo(self): self.whole.pause(); return len(self.heard)
    def get(self): return self.heard.popleft()
    def tx_fifo(self): return len(self.say)
    def put(self, byte, shift): self.say.append(byte)
    def exec(self, what):
        if what in (None, 'pull()') and self.say: self.say.popleft()      # None: PULL, see pico_main.py
    def active(self, on): pass


class Radio:
    """network.WLAN. at_home: does the network at home let us in?"""
    IF_AP, IF_STA, PM_NONE, at_home, made = 'own', 'home', 0, True, []
    def __init__(self, kind): self.kind, self.on, self.joined, self.settings = kind, False, False, {}; Radio.made.append(self)
    def active(self, on): self.on = on
    def config(self, **settings): self.settings.update(settings)
    def connect(self, name, password): self.settings.update(ssid=name, key=password); self.joined = Radio.at_home
    def isconnected(self): return self.joined
    def ifconfig(self): return ('127.0.0.1' if self.on and (self.kind == 'own' or self.joined) else '0.0.0.0',)


REAL_POLL = select.poll
sys.setswitchinterval(0.0001)                   # the threads here take turns all the time
select.poll = Poll                              # before web.py and main() look at it
network = sys.modules['network'] = types.SimpleNamespace(WLAN=Radio, hostname=lambda name: None)


class Stay(urllib.request.HTTPRedirectHandler):
    """Show where the Pico sends us, and do not go there"""
    def redirect_request(self, *_): return None


def question(name, kind=1, number=0x1234):
    """What a phone asks its DNS server. kind: 1 for an IPv4 address, 28 for IPv6, 65 for HTTPS"""
    return struct.pack('>6H', number, 0x100, 1, 0, 0, 0) + b''.join(bytes([len(p)]) + p.encode() for p in name.split('.')) + struct.pack('>BHH', 0, kind, 1)


class Whole:
    """Takes the place of the Trade or Battle as the partner of a Sim. pico, box: the ones it uses inside."""

    def __init__(self, sim, pico, box, page=PROJ / 'pico/page.gz', wifi=None):
        self.s, self.pico, self.box = sim, pico, box
        self.wires, self.extra, self.turns, self.off, self.offs = None, 0, 0, None, []
        self.cleaned, self.dirty = None, 0      # the longest time without a memory clean-up, in ms
        self.did = self.most = 0                # commands, names and clean-ups in one pass of the main loop
        self.go, self.stop, self.answers, self.failed, self.restarted = threading.Semaphore(0), threading.Semaphore(0), queue.Queue(), None, False
        self.usb, self.exposed, self.lock = Usb(), 0, threading.RLock()
        folder = pathlib.Path(tempfile.mkdtemp()); os.chdir(folder)     # the Pico's files. One Pico in each process
        if page.exists(): (folder / 'page.gz').write_bytes(page.read_bytes()); (folder / 'icon.png').write_bytes((page.parent / 'icon.png').read_bytes())
        if wifi: (folder / 'wifi.json').write_text(json.dumps(wifi))
        main.SAVED, main.TEAM, main.THINK = 'pokemon.bin', 'team.bin', 'think.txt'
        main.Battle, main.Opponent = lambda: pico, self.opponent
        main.rp2.StateMachine, main.sys, main.print, main.time = self.new_wires, types.SimpleNamespace(stdin=self.usb), self.printed, self
        main.gc = types.SimpleNamespace(collect=self.collect, disable=lambda: None)     # a real one takes longer here than there
        main.disable_irq, main.enable_irq, main.reset = self.irq_off, self.irq_on, self.reset
        sys.modules['pico_engine'] = types.SimpleNamespace(Engine=lambda path: Engine())
        time.ticks_ms, time.ticks_diff = self.ticks_ms, self.ticks_diff
        import web, wifi as radio
        for module in (web, radio): module.ticks_ms = self.ticks_ms
        web.Web.__init__.__defaults__ = (0, 'page.gz', 0)               # any free ports
        web.Web.__init__, start = self.keep(web.Web.__init__), web.Web.__init__
        self.web = None
        threading.Thread(target=self.live, daemon=True).start()
        self.turn(1)
        web.Web.__init__ = start
        sim.partner, sim.fifo = self, [(0, self.first)]
        event = sim._event
        def look(ev): event(ev); self.turn(TURNS)
        sim._event = look
        if L.gb_run.__name__ != 'sliced':
            run = L.gb_run
            def sliced(g, t): return run(g, min(t, SLICE))
            L.gb_run = sliced

    # What the program finds in place of the hardware

    def keep(self, start):
        def init(web, run, *args, **more):
            def counted(line): self.did += 1; return run(line)
            self.web, guide = web, web.guide
            def one(): self.did += 1; return guide()
            web.guide = one; start(web, counted, *args, **more)
        return init

    def opponent(self, trade, engine, think): self.box.think = think; return self.box
    def new_wires(self, *_, **__): self.wires = Wires(self); return self.wires
    def printed(self, *what): self.answers.put(' '.join(map(str, what)))
    def ticks_ms(self): return int(L.gb_time(self.s.g, 0) / T_PER_US / 1000 + self.extra)
    def ticks_diff(self, a, b): return a - b
    def ticks_add(self, a, b): return a + b
    def sleep_ms(self, ms): assert self.off is None, 'it sleeps with the interrupts off, so for ever'; self.extra += ms
    def collect(self):
        self.did += 1; now = self.ticks_ms(); self.dirty = max(self.dirty, now - (now if self.cleaned is None else self.cleaned)); self.cleaned = now
    def reset(self): self.restarted = True; raise SystemExit
    def irq_off(self): assert self.off is None; self.off = self.ticks_ms(); return 7
    def irq_on(self, state): assert state == 7; self.offs.append(self.ticks_ms() - self.off); self.off = None

    # Taking turns with it

    def live(self):
        self.go.acquire()
        try: main.main()
        except BaseException as e: self.failed = e
        while True: self.stop.release(); self.go.acquire()

    def pause(self):
        """The program begins its main loop again."""
        self.turns -= 1; self.most, self.did = max(self.most, self.did), 0
        if self.turns < 0: self.stop.release(); self.go.acquire()

    def turn(self, n):
        with self.lock:
            self.turns = n; self.go.release(); self.stop.acquire()
            if self.failed and not self.restarted: raise self.failed

    # What a Sim needs from its partner

    busy = property(lambda self: self.pico.busy)
    message = property(lambda self: self.pico.message)
    first = property(lambda self: self.wires.say.popleft() if self.wires.say else self.pico.first)

    def on_byte(self, byte):
        if self.pico.busy and self.off is None: self.exposed += 1       # Wi-Fi could have made this one late
        wires = self.wires; wires.say.clear(); wires.heard.append(byte)
        for _ in range(100):
            self.turn(1)
            if wires.say: break
        reply = self.wires.say.popleft()
        self.turn(2)
        return reply

    # Talking to it

    def idle(self, ms=0.1):
        """Time goes by without the Game Boy."""
        with self.lock: self.extra += ms; self.turn(1)

    def ask(self, line):
        """Over USB"""
        with self.lock:
            while not self.answers.empty(): self.answers.get()
            self.usb.waiting.extend(line.encode() + b'\n')
            for _ in range(20000):
                self.idle()
                if not self.answers.empty(): break
            answer = self.answers.get_nowait()
        if answer.startswith('ERR'): raise ValueError(answer[4:])
        return answer[3:].strip()

    port = property(lambda self: self.web.door.getsockname()[1])

    def get(self, path, data=None, wait=20, **headers):
        """Over Wi-Fi: (status, body, headers). Somebody else has to let time go by."""
        body = None if data is None else data if isinstance(data, bytes) else json.dumps(data).encode()
        asked = urllib.request.Request('http://127.0.0.1:%d%s' % (self.port, path), body,
                                       {'Content-Type': 'application/json', **{k.replace('_', '-'): v for k, v in headers.items()}})
        try:
            with urllib.request.build_opener(Stay).open(asked, timeout=wait) as f: return f.status, f.read(), f.headers
        except urllib.error.HTTPError as e: return e.code, e.read(), e.headers

    def name(self, asked, wait=2):
        """Ask for a name, as get() does for a page: the answer, or None"""
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(wait); s.sendto(asked, ('127.0.0.1', self.web.names.getsockname()[1]))
            try: return s.recv(600)
            except TimeoutError: return None

    def meanwhile(self, look, *args, **more):
        """Let time go by while look() waits for an answer. Returns that."""
        out = []
        def run():
            try: out.append(look(*args, **more))
            except BaseException as e: out.append(e)
        t = threading.Thread(target=run, daemon=True); t.start()
        while t.is_alive(): self.idle(); time.sleep(0)
        if isinstance(out[0], BaseException): raise out[0]
        return out[0]
