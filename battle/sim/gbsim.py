"""Drive the real Pokemon Red ROM with a simulated link partner. Your ROM and save are only read, never changed.

Put your own files in the main folder as red.gb and red.sav, or say where they are:
    RED_ROM=/path/to/red.gb RED_SAV=/path/to/red.sav python3 ...
"""
import ctypes, os, pathlib, re, subprocess

HERE = pathlib.Path(__file__).parent
PROJ = HERE.parent.parent
ROM, SAV = (pathlib.Path(os.environ.get(name) or PROJ / file) for name, file in (('RED_ROM', 'red.gb'), ('RED_SAV', 'red.sav')))
for f in (ROM, SAV):
    if not f.exists():
        raise SystemExit(f'The tests need your own Pokemon Red game and save: {f} is missing. See battle/README.md.')
ROM, SAV = ROM.read_bytes(), SAV.read_bytes()
A, B, SELECT, START, RIGHT, LEFT, UP, DOWN = (1 << i for i in range(8))
T_PER_US = 4.194304
FRAME = 70224

lib = HERE / 'dmg.dylib'
if not lib.exists() or lib.stat().st_mtime < (HERE / 'dmg.c').stat().st_mtime:
    tmp = f'{lib}.{os.getpid()}'
    subprocess.run(['clang', '-O2', '-shared', '-o', tmp, str(HERE / 'dmg.c')], check=True)
    os.replace(tmp, lib)
L = ctypes.CDLL(str(lib))
L.gb_new.restype = ctypes.c_void_p
L.gb_time.restype = ctypes.c_uint64
for f in ('gb_sent', 'gb_peek'):
    getattr(L, f).restype = ctypes.c_uint8

CHARS = {0x7F: ' ', 0x50: '', 0xE0: "'", 0xE1: 'PK', 0xE2: 'MN', 0xE3: '-', 0xE6: '?', 0xE7: '!', 0xE8: '.', 0xEC: '>',
         0xED: '>', 0xEE: 'v', 0xEF: '♂', 0xF2: '.', 0xF3: '/', 0xF5: '♀', 0xF0: '$', 0xF1: 'x', 0x6E: 'Lv', 0xBB: "'d", 0xBD: "'s",
         0xBE: "'t", 0xBF: "'v", 0xE4: "'r", 0xE5: "'m", 0x75: '…', 0x9C: ':', 0x9A: '(', 0x9B: ')', 0xBA: 'é'}
for i in range(26):
    CHARS[0x80 + i] = chr(65 + i); CHARS[0xA0 + i] = chr(97 + i)
for i in range(10):
    CHARS[0xF6 + i] = str(i)


def text(b):
    s = ''
    for c in b:
        if c == 0x50:
            break
        s += CHARS.get(c, '~')
    return s


def pokecenter_save(sav=SAV, x=11, y=4):
    """Copy of the save with the player standing at the Cable Club counter in Viridian Pokecenter."""
    d = bytearray(sav)
    W = lambda a: 0x25A3 + a - 0xD2F7
    width = 7
    ptr = 0xC6E8 + 7 + width + (width + 6) * (y >> 1) + (x >> 1)
    d[W(0xD35E)] = 0x29                                  # wCurMap = VIRIDIAN_POKECENTER
    d[W(0xD35F)] = ptr & 0xFF; d[W(0xD360)] = ptr >> 8   # wCurrentTileBlockMapViewPointer
    d[W(0xD361)] = y; d[W(0xD362)] = x                   # wYCoord, wXCoord
    d[W(0xD363)] = y & 1; d[W(0xD364)] = x & 1           # wYBlockCoord, wXBlockCoord
    d[0x3523] = ~sum(d[0x2598:0x3523]) & 0xFF
    return bytes(d)


class Sim:
    """partner: object with on_byte(b)->reply and .first (reply preloaded before any byte arrives)."""

    def __init__(self, sav, partner, latency_us=60, drop=None):
        self.g = ctypes.c_void_p(L.gb_new(ROM, len(ROM), bytes(sav), len(sav)))
        self.partner, self.latency_us, self.drop = partner, latency_us, drop
        self.fifo = [(0, partner.first)] if partner else []
        self.log, self.frames, self.margin, self.late = [], 0, 1e9, 0
        self.n = 0; self.cur = 0xFF; self.messages = []

    def close(self):
        L.gb_free(self.g)

    def _event(self, ev):
        if ev & 2:                                        # first falling edge: PIO latches whatever reply is queued
            now = L.gb_time(self.g, 2)
            if self.n:                                    # conservative: measure to the SC write, not to the edge
                self.margin = min(self.margin, (L.gb_time(self.g, 1) - L.gb_time(self.g, 3)) / T_PER_US)
            if self.partner is None:
                self.cur = 0xFF
            elif self.fifo and self.fifo[0][0] <= now:
                self.cur = self.fifo.pop(0)[1]
            else:
                self.cur = 0xFE; self.late += 1
            L.gb_reply(self.g, self.cur)
        if ev & 4:                                        # 8th rising edge: the byte is complete on both sides
            out = L.gb_sent(self.g); self.n += 1
            self.log.append((self.frames, out, self.cur))
            if self.partner:
                lat = self.latency_us(self) if callable(self.latency_us) else self.latency_us
                reply = self.partner.on_byte(out)
                if not self.partner.busy:
                    self.fifo.clear()
                self.fifo.append((L.gb_time(self.g, 3) + int(lat * T_PER_US), reply))
                if not self.messages or self.messages[-1] != self.partner.message:
                    self.messages.append(self.partner.message)
        if ev & 1:
            self.frames += 1

    def run(self, frames):
        end = L.gb_time(self.g, 0) + frames * FRAME
        while (now := L.gb_time(self.g, 0)) < end:
            self._event(L.gb_run(self.g, int(end - now)))

    def step(self, tcycles=FRAME):
        """Run to the next event. Returns the index of the breakpoint that was hit, or None."""
        ev = L.gb_run(self.g, tcycles)
        self._event(ev)
        return L.gb_hit(self.g) if ev & 8 else None

    def press(self, b, hold=4, wait=12):
        L.gb_buttons(self.g, b); self.run(hold); L.gb_buttons(self.g, 0); self.run(wait)

    def peek(self, a, n=None):
        if n is None:
            return L.gb_peek(self.g, a)
        buf = ctypes.create_string_buffer(n)
        L.gb_read(self.g, a, n, buf)
        return buf.raw

    def screen(self):
        t = self.peek(0xC3A0, 360)
        return [''.join((CHARS.get(c, '·') or ' ')[0] if c else ' ' for c in t[r * 20:r * 20 + 20]) for r in range(18)]

    def show(self):
        print('\n'.join('|' + r + '|' for r in self.screen()))

    def sees(self, pat):
        return re.search(pat, '\n'.join(self.screen())) is not None

    def until(self, pat, frames=900, press=None, every=20):
        for i in range(frames // every + 1):
            if self.sees(pat):
                return self
            if press:
                self.press(press, 3, every - 3)
            else:
                self.run(every)
        raise AssertionError('\n'.join(r for r in self.screen() if r.strip()) + f'\nnever saw {pat!r} (frame {self.frames}, last bytes {[(hex(a), hex(b)) for _, a, b in self.log[-12:]]})')

    def party(self):
        n = self.peek(0xD163)
        return [dict(species=self.peek(0xD164 + i), mon=self.peek(0xD16B + 44 * i, 44),
                     ot=self.peek(0xD273 + 11 * i, 11), nick=self.peek(0xD2B5 + 11 * i, 11)) for i in range(n)]
