"""Things a real session does besides fighting: run away, play again without leaving the room, wait for a slow AI, a noisy wire."""
import multiprocessing, random
import sync_test as t
from gen1_battle import BATTLE


def again(g):
    """Sit down at the table again."""
    g.s.run(400)
    assert g.s.peek(0xD35E) == 0xF0, 'not back in the Colosseum'
    old = g.box.duel
    g.wants_for, g.before = -1, None
    for _ in range(40):
        g.s.press(t.A, 4, 30)
        if g.pico.state: break
    g.to_battle = lambda: None
    while g.box.duel is old:
        g.s.step(); g.box.catch_up()


def rematch(_):
    g = t.Game(77, t.ALL, quick=True, size=3)
    out = [g.play()]
    for _ in range(2):
        again(g); out.append(g.play())
    return 'three battles in a row: %s, %d turns compared' % (out, g.turns)


def run_away(_):
    g = t.Game(78, t.ALL, quick=True); menu = g.menu
    def choose():
        if len(g.box.duel.log) < 3: return menu()
        y, x, cur = g.s.peek(0xCC24, 3)
        return t.RIGHT if x == 9 else t.A if cur else t.DOWN
    g.menu = choose
    try: g.play()
    except t.Mismatch: pass                     # after running there is no winner to compare
    assert g.box.duel.ran and g.pico.message == 'battle over'
    g.s.run(900)
    assert g.s.peek(0xD35E) == 0xF0
    return 'RUN on turn 4: battle over, back in the room'


def slow_ai(_):
    g = t.Game(79, t.ALL, quick=True, size=3); choose, work = g.pico.choose, g.box.work; held = []; since = [None]; longest = [0]
    g.pico.choose = lambda *choice: held.append(choice)
    def late():                                 # the AI's answer arrives 10 seconds after the player's
        since[0] = (since[0] or g.s.frames) if g.pico.waiting else None
        if held and since[0] and g.s.frames - since[0] >= 600:
            longest[0] = max(longest[0], g.s.frames - since[0]); choose(*held.pop())
        return work()
    g.box.work = late
    out = g.play()
    return 'AI that thinks for %d s: %s, %d turns compared' % (longest[0] / 59.7, out, g.turns)


def noise(_):
    """One byte in 50 from the Game Boy arrives garbled during the battle."""
    g = t.Game(80, t.ALL, quick=True); real = g.pico.on_byte; r = random.Random(1); hits = [0]
    def on_byte(b):
        if g.pico.state == BATTLE and r.random() < 0.02:
            b = r.choice((0x01, 0xFD, 0x00, 0x60 + r.randrange(16), r.randrange(256))); hits[0] += 1
        return real(b)
    g.pico.on_byte = on_byte
    out = g.play()
    return 'noisy wire, %d garbled bytes: %s, %d turns compared' % (hits[0], out, g.turns)


def call(f):
    return f(0)


if __name__ == '__main__':
    with multiprocessing.Pool(4) as p:
        for r in p.imap(call, (rematch, run_away, slow_ai, noise)): print(r)
