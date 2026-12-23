"""Play whole link battles on the real Red ROM against the engine and compare them at the start of every turn.

Both teams are random. The Game Boy's team can have any move, ours follows the rules in gen1_duel.py.

    python3 sync_test.py 100                    100 battles with random teams
    python3 sync_test.py 40 --with Fly,Dig      every Pokemon knows one of these moves
"""
import argparse, collections, json, multiprocessing, random, sys, time, traceback

sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent / 'sim'))
from gbsim import *
from pico_main import usb, Battle, Box
from gen1_duel import SWITCH, MOVE, PASS, NOT_FOR_US, POKEDEX, TYPES, WIN, LOSE, TIE

MOVES = {v['id']: k for k, v in json.load(open(PROJ / 'moves_with_pp.json')).items() if 0 < v['id'] < 165}
IDS = {k: i for i, k in MOVES.items()}
SPECIES = [i + 1 for i, d in enumerate(POKEDEX) if d]
BP = [(0x0F, 0x4233, 'turn'), (0, 0x3AD9, 'menu'), (0x04, 0x77AA, 'end')]
MAIN = lambda a: 0x2F2C + a - 0xD163            # party data in the save file


def word(b, i=0):
    return b[i] << 8 | b[i + 1]


def random_mon(r, moves, low_pp=0.1, must=()):
    """A 44-byte party Pokemon with real stats, any species, and four moves from the list."""
    sp = r.choice(SPECIES); dex = POKEDEX[sp - 1]
    base = ROM[0x425B:0x425B + 28] if dex == 151 else ROM[0xE * 0x4000 + 0x3DE + 28 * (dex - 1):][:28]
    assert base[0] == dex
    level = r.choice((50, 100, r.randint(5, 100)))
    dv = [r.randint(0, 15) for _ in range(4)]   # attack, defense, speed, special
    dvs = [sum((d & 1) << 3 - i for i, d in enumerate(dv))] + dv
    ev = [r.choice((0, 65535, r.randint(0, 65535))) for _ in range(5)]
    stats = []
    for i in range(5):
        root = min(255, next(k for k in range(257) if k * k >= ev[i]))
        stats.append(((base[1 + i] + dvs[i]) * 2 + root // 4) * level // 100 + (level + 10 if i == 0 else 5))
    mv = r.sample(moves, min(4, len(moves))); pps = []
    if must:
        m = r.choice(must)
        if m not in mv: mv[r.randrange(len(mv))] = m
    for m in mv:
        pp, ups = ROM[0xE * 0x4000 + 6 * (m - 1) + 5], r.randint(0, 3)
        top = pp + ups * min(7, pp // 5)
        pps.append(ups << 6 | (r.randint(0, 2) if r.random() < low_pp else top))
    mv += [0] * (4 - len(mv)); pps += [0] * (4 - len(pps))
    b16 = lambda v: v.to_bytes(2, 'big')
    return (bytes([sp]) + b16(stats[0]) + bytes([0, 0, base[6], base[7], base[8]]) + bytes(mv) + b16(r.randint(0, 65535))
            + (level ** 3).to_bytes(3, 'big') + b''.join(map(b16, ev)) + bytes([dv[0] << 4 | dv[1], dv[2] << 4 | dv[3]])
            + bytes(pps) + bytes([level]) + b''.join(map(b16, stats)))


def party_block(mons, name):
    """The 404 bytes: count, species list, 6 Pokemon, 6 trainer names, 6 nicknames."""
    enc = lambda s: bytes(0x80 + ord(c) - 65 for c in s).ljust(11, b'\x50')
    n = len(mons)
    species = bytes(m[0] for m in mons) + b'\xFF'
    return (bytes([n]) + species.ljust(7, b'\0') + b''.join(mons).ljust(264, b'\0')
            + (enc(name) * n).ljust(66, b'\x50') + b''.join(enc('MON' + chr(65 + i)) for i in range(n)).ljust(66, b'\x50'))


def save_with(mons):
    d = bytearray(pokecenter_save())
    d[MAIN(0xD163):MAIN(0xD163) + 404] = party_block(mons, 'RED')
    d[0x3523] = ~sum(d[0x2598:0x3523]) & 0xFF
    return bytes(d)


def alive(hp, status):
    """HP and status of a benched Pokemon. The game leaves an old status on fainted ones; nothing reads it again."""
    return (hp, status) if hp else 'fainted'


def game_side(s, enemy):
    """One side of the battle as the game has it in memory."""
    a = dict(mon=0xCFE5, party=0xD8A4, count=0xD89C, idx=0xCFE8, mod=0xCD2E, st=0xD067, conf=0xD070, tox=0xD071, dis=0xD072,
             sub=0xCCD8, att=0xD06F, bide=0xCD05) if enemy else \
        dict(mon=0xD014, party=0xD16B, count=0xD163, idx=0xCC2F, mod=0xCD1A, st=0xD062, conf=0xD06B, tox=0xD06C, dis=0xD06D,
             sub=0xCCD7, att=0xD06A, bide=0xD074)
    m = s.peek(a['mon'], 29); s1, s2, s3 = s.peek(a['st'], 3)
    flags = s1 | (s2 >> 1 & 3) << 8 | (s2 >> 4 & 15) << 10 | (s3 & 15) << 14
    out = dict(active=s.peek(a['idx']), species=POKEDEX[m[0] - 1], hp=word(m, 1), status=m[4], types=(m[5], m[6]),
               moves=tuple(m[8:12]), level=m[14], stats=tuple(word(m, i) for i in (15, 17, 19, 21, 23)),
               boosts=tuple(b - 7 for b in s.peek(a['mod'], 6)), flags=flags)
    if flags & 0x80: out['confusion'] = s.peek(a['conf'])
    if flags & 0x23: out['attacks'] = s.peek(a['att'])
    if flags & 0x01: out['bide'] = word(s.peek(a['bide'], 2))
    if flags & 0x400: out['substitute'] = s.peek(a['sub']) + 1
    if flags & 0x4000: out['toxic'] = s.peek(a['tox'])
    out['disabled'] = s.peek(a['dis'])
    party = s.peek(a['party'], 264)
    out['party'] = [alive(word(party, 44 * i + 1), party[44 * i + 4]) for i in range(s.peek(a['count']))]
    out['party'][out['active']] = 'fighting'
    if not enemy:                               # the game does not keep count of the enemy's PP
        out['pp'] = tuple(m[25:29])
        out['party_pp'] = [tuple(party[44 * i + 29:44 * i + 33]) for i in range(s.peek(a['count']))]
    return out


def engine_side(b, p):
    """The same, as the engine has it."""
    raw = b.raw()[88 * p:88 * p + 88]; le = lambda i: raw[i] | raw[i + 1] << 8
    vol = int.from_bytes(raw[16:24], 'little'); flags = vol & 0x3FFFF
    sets = bytes(b.teams)[108 * p:108 * p + 108]
    act = raw[80] - 1; mon = lambda i: raw[32 + 8 * i:40 + 8 * i]; me = mon(act)
    signed = lambda n: n - 16 if n > 7 else n
    dis = vol >> 56 & 7, vol >> 52 & 15
    out = dict(active=act, species=raw[10], hp=me[0] | me[1] << 8, status=me[6] & 0x7F,
               types=(TYPES[raw[11] & 15], TYPES[raw[11] >> 4]), moves=tuple(raw[24:32:2]), level=sets[18 * act + 16],
               stats=(sets[18 * act] | sets[18 * act + 1] << 8,) + tuple(le(i) for i in (2, 4, 6, 8)),
               boosts=tuple(signed(raw[12 + i // 2] >> 4 * (i & 1) & 15) for i in range(6)), flags=flags)
    if flags & 0x80: out['confusion'] = vol >> 18 & 7
    if flags & 0x23: out['attacks'] = vol >> 21 & 7
    if flags & 0x01: out['bide'] = vol >> 24 & 0xFFFF
    if flags & 0x400: out['substitute'] = vol >> 40 & 0xFF
    if flags & 0x4000: out['toxic'] = vol >> 59
    out['disabled'] = dis[0] << 4 | dis[1]
    n = sum(1 for x in raw[80:86] if x)
    out['party'] = [alive(mon(i)[0] | mon(i)[1] << 8, mon(i)[6] & 0x7F) for i in range(n)]
    out['party'][act] = 'fighting'
    if p == 0:
        out['pp'] = tuple(raw[25:32:2])
        out['party_pp'] = [tuple(mon(i)[2:6]) for i in range(n)]
    return out


class Mismatch(Exception):
    pass


class Game:
    def __init__(self, seed, moves, size=6, mine=None, theirs=None, pick=None, player=None, low_pp=0.1, quick=False, must=(), switch=0.15):
        self.quick, self.switch = quick, switch # no attack animations, fast text; how often to switch
        self.r = r = random.Random(seed)
        our_moves = [m for m in moves if m not in NOT_FOR_US]
        ours = mine or [random_mon(r, our_moves, 0, [m for m in must if m not in NOT_FOR_US]) for _ in range(size)]
        red = theirs or [random_mon(r, moves, low_pp, must) for _ in range(size)]
        self.player = player or self.some
        self.pico = Battle()                    # the code that runs on the Pico
        self.box = Box(self.pico, pick or self.some)
        self.usb = usb(self.pico, self.box)
        self.usb('TEAM ' + (b'\x80' + b'\x50' * 10 + party_block(ours, 'AI')).hex())
        self.red, self.ours = red, ours
        self.s = Sim(save_with(red), self.pico, latency_us=60)
        self.turns = self.checked = 0; self.used = collections.Counter(); self.before = None; self.want = None; self.wants_for = -1

    def some(self, battle, legal):
        """Mostly attack, switch now and then."""
        moves = [c for c in legal if c & 3 != SWITCH]
        return self.r.choice(moves if moves and (len(moves) == len(legal) or self.r.random() < 1 - self.switch) else legal)

    def to_battle(self):
        s = self.s
        s.run(600)
        for _ in range(40):
            s.press(START, 4, 20)
            if s.sees('CONTINUE'): break
        s.press(A, 4, 60)
        L.gb_poke(s.g, 0xD367, s.peek(0xD367) & 0x7F)   # load the Pokecenter's map header from the ROM
        s.press(A, 4, 200); s.press(UP, 6, 20); s.press(A, 4, 30)
        s.until('apply here|linked by|reserved', press=A, every=20)
        s.until('YES', press=A); s.press(A, 4, 30)
        s.until('COLOSSEUM', frames=1500, press=A, every=30)
        for _ in range(20):
            if s.peek(0xCC26) == 1: break       # the cursor is on COLOSSEUM
            s.press(DOWN, 3, 20)
        s.press(A, 12, 60); s.run(300)
        assert s.peek(0xD35E) == 0xF0, 'not in the Colosseum: map %02X' % s.peek(0xD35E)
        s.press(RIGHT, 8, 20); s.press(A, 4, 0)
        for bank, pc, _ in BP:
            L.gb_break(s.g, bank, pc)

    def compare(self, end=False):
        s, d = self.s, self.box.duel
        bad = []
        for p, who in enumerate(('Game Boy', 'our')):
            g, e = game_side(s, p == 1), engine_side(d.battle, p)
            if end and (g['hp'] == 0 or e['hp'] == 0):
                g, e = ({k: x[k] for k in ('active', 'hp', 'party')} for x in (g, e))
            if end:                             # nothing reads these two again once the battle is over
                for x in (g, e):
                    if 'flags' in x: x['flags'] &= ~0x808
            bad += ['%s %s: game %s, engine %s' % (who, k, g.get(k), e.get(k)) for k in sorted(set(g) | set(e)) if g.get(k) != e.get(k)]
        rng, i = s.peek(0xD148, 9), s.peek(0xCCDE)
        g = [(v * 5 + 1) & 255 if k < i else v for k, v in enumerate(rng)] + [i]
        e = list(d.battle.raw()[182:192])
        if g != e: bad.append('random numbers: game %s, engine %s' % (g, e))
        if self.before and len(d.log) == self.before[0] + 1:
            for c, moves in zip(d.log[-1], self.before[1]):
                if c & 3 == MOVE and c >> 2: self.used[moves[(c >> 2) - 1]] += 1
        raw = d.battle.raw()
        self.before = len(d.log), (raw[24:32:2], raw[112:120:2])
        if bad: raise Mismatch('; '.join(bad))
        self.checked += 1

    def menu(self):
        """The game is waiting for a button. Return the one that leads to the choice we want."""
        s, d = self.s, self.box.duel
        y, x, cur = s.peek(0xCC24, 3)
        if self.wants_for != len(d.log):
            self.want, self.wants_for = self.player(d.battle, d.battle.choices(0, d.kind0)), len(d.log)
            self.pressed = 0
        self.pressed += 1
        if self.pressed > 80:
            raise Mismatch('the game will not accept choice %s' % self.want)
        kind, n = self.want & 3, self.want >> 2
        if y == 0xE:                            # FIGHT / PKMN menu
            if (x == 0xF) != (kind == SWITCH): return RIGHT if x == 9 else LEFT
            return UP if cur else A
        if (y, x) == (0xC, 5): goal = n         # move list, counted from 1
        elif (y, x) == (1, 0): goal = d.battle.order(0)[n - 1] - 1   # party
        elif (y, x) == (0xC, 0xC): goal = 0     # SWITCH / STATS / CANCEL
        else: raise Mismatch('unknown menu at %d,%d' % (y, x))
        return A if cur == goal else DOWN if cur < goal else UP

    def play(self, max_turns=400):
        s = self.s
        self.to_battle()
        release = ready = 0; quiet = s.frames; last = polled = -1
        while True:
            hit = s.step(); f = s.frames
            if f != polled or hit is not None:
                polled = f; self.box.catch_up()
            if release and f >= release:
                L.gb_buttons(s.g, 0); release = 0
            if hit is None:
                if f - quiet > 4000: raise Mismatch('the game stopped moving')
                continue
            name = BP[hit][2]
            d = self.box.duel
            if name == 'turn':
                quiet = f
                if d is None: raise Mismatch('the battle began before the parties were swapped')
                if len(d.log) == last: continue
                last = len(d.log)
                if d.over: raise Mismatch('the engine says the battle is over, the game goes on')
                if self.quick:
                    L.gb_poke(s.g, 0xD355, 0x81)
                if (d.kind0, d.kind1) != (MOVE, MOVE): raise Mismatch('the game starts a turn, the engine waits for a replacement')
                self.compare(); self.turns += 1
                if self.turns > max_turns: return 'stopped'
            elif name == 'end':
                if not d.over: raise Mismatch('the game says the battle is over, the engine goes on')
                self.compare(end=True)
                g = {0: 'win', 1: 'lose', 2: 'tie'}[s.peek(0xCF0B)]
                e = {WIN: 'win', LOSE: 'lose', TIE: 'lose'}.get(d.result, d.result)
                # When both teams are wiped out together, the game tells both players YOU LOSE.
                if g != e: raise Mismatch('winner: game says %s, engine says %s' % (g, e))
                return g
            elif name == 'menu' and not release and f >= ready:
                L.gb_buttons(s.g, self.menu()); release, ready = f + 3, f + 9


def one(args):
    seed, kw = args
    g = None
    try:
        g = Game(seed, **kw)
        out = g.play()
    except Mismatch as e:
        out = 'MISMATCH ' + str(e)
    except Exception:
        out = 'ERROR ' + traceback.format_exc(limit=-2)
    res = seed, out, g.turns if g else 0, g.used if g else {}, g.s.margin if g else 1e9, g.s.late if g else 0
    if g: g.s.close()
    return res


ALL = sorted(MOVES)                             # everything but Struggle, which has to be earned

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('battles', type=int); p.add_argument('--seed', type=int, default=0)
    p.add_argument('--with', dest='must', default=''); p.add_argument('--size', type=int, default=6)
    p.add_argument('--slow', action='store_true', help='keep the attack animations, as in a real link battle')
    p.add_argument('--switch', type=float, default=0.15, help='how often to switch, from 0 to 1')
    p.add_argument('--jobs', type=int, default=6); p.add_argument('--show', type=int, default=3)
    a = p.parse_args()
    must = [IDS[m] for m in a.must.split(',') if m]
    kw = dict(moves=ALL, quick=not a.slow, must=must, size=a.size, switch=a.switch)
    t = time.time(); c = collections.Counter(); used = collections.Counter(); turns = late = shown = 0; tight = 1e9
    with multiprocessing.Pool(a.jobs) as pool:
        for seed, out, k, u, margin, l in pool.imap_unordered(one, [(a.seed + i, kw) for i in range(a.battles)]):
            turns += k; late += l; tight = min(tight, margin); used.update(u); c[out.split()[0]] += 1
            if out[0] in 'ME' and shown < a.show:
                shown += 1; print('  seed %d, turn %d: %s' % (seed, k, out[:500]))
    print('%s%s: %d turns compared, %.0f s, late replies %d, tightest gap %.0f us' % (a.must + ' ' if must else '', dict(c), turns, time.time() - t, late, tight))
    if must: print('  used:', {MOVES[m]: used[m] for m in must})
    else:
        rare = [MOVES[m] for m in ALL if used[m] == 0]
        print('  moves chosen: %d of %d. Never chosen: %s' % (len(ALL) - len(rare), len(ALL), rare or 'none'))
