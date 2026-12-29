"""The Pico's own main.py on the Mac, with its hardware modules replaced, so tests go through its USB commands."""
import os, sys, types
from gbsim import PROJ

none = lambda *a, **k: None
PIO = types.SimpleNamespace(OUT_HIGH=0, SHIFT_LEFT=0)
sys.modules['rp2'] = types.SimpleNamespace(asm_pio=lambda **k: lambda f: f, asm_pio_encode=none, PIO=PIO, StateMachine=none)
Pin = type('Pin', (), dict(IN=0, PULL_UP=0, __init__=none))
sys.modules['machine'] = types.SimpleNamespace(Pin=Pin, mem32={}, disable_irq=none, enable_irq=none, reset=none)
sys.path[:0] = [str(PROJ / 'pico'), str(PROJ / 'battle/native')]
import main
from gen1_battle import Battle
from gen1_duel import Opponent
from gen1_gauntlet import Gauntlet
from gen1_teams import Stock
from mac_engine import Engine

main.SAVED = main.TEAM = main.THINK = os.devnull                  # the tests save nothing


def usb(partner, box=None, stock=None, gauntlet=None):
    """What pico_link.ask() does, without the cable: send a line, return the answer or raise."""
    stock = stock or Stock(partner, box, os.devnull + '/')          # they cannot store anything there
    gauntlet = gauntlet or Gauntlet(partner, box, os.devnull + '/')
    def ask(line):
        try:
            answer = main.command(line, None, partner, box, stock, gauntlet)
        except Exception as e:
            answer = 'ERR %s' % e
        if answer.startswith('ERR'):
            raise ValueError(answer[4:])
        return answer[3:].strip()
    return ask


class Box(Opponent):
    """The Pico's opponent. pick(battle, legal) can choose in place of the AI, to try everything."""

    def __init__(self, trade, pick=None, think=3000):
        super().__init__(trade, Engine(), think)
        self.pick = pick

    def start(self, legal):
        if self.pick:
            self.duel.ours = self.pick(self.duel.battle, legal)
        else:
            super().start(legal)

    def catch_up(self):
        while self.work():
            pass
        if self.trade.fled:
            raise ValueError(self.trade.message)
