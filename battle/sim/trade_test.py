import sys
from gbsim import *
from mons import *
import gen1_trade as gt
from gen1_battle import Battle
gt.Trade = Battle                               # what main.py runs: trades and battles in one
from probe import to_counter

def enter_trade_center(s, partner=None, quiet=False):
    """From the counter: talk, save, choose Trade Center, sit down."""
    s.press(A,4,30)
    s.until('apply here|linked by|reserved', press=A, every=20)
    s.until('YES', press=A)
    s.press(A,4,30)
    s.until('TRADE CENTER', frames=1500, press=A, every=30)
    s.press(A,12,60); s.run(300)
    assert s.peek(0xD35E)==0xEF, hex(s.peek(0xD35E))
    return s
def sit(s):
    s.press(RIGHT,8,20); s.press(A,4,20)
    s.until('CANCEL', frames=1500)
    s.run(30); return s
def pick_and_trade(s, slot=0, accept=True):
    for _ in range(slot): s.press(DOWN,4,10)
    s.press(A,4,20); s.until('STATS'); s.press(RIGHT,4,10); s.press(A,4,10)
    s.until('will', frames=900); s.run(40); s.press(A,6,10); s.until('be traded', frames=600); s.run(40)
    if not accept: s.press(DOWN,4,10)
    s.press(A,4,30)
    return s
def new(block, latency=60, sav=None):
    p=gt.Trade(); p.load(block)
    return to_counter(Sim(sav or pokecenter_save(), p, latency_us=latency)), p

if __name__=='__main__':
    block=build()
    s,p=new(block)
    s.log.clear(); s.n=0; s.late=0; s.margin=1e9
    enter_trade_center(s); print(p.events); p.events.clear()
    sit(s); s.show(); print(p.events); p.events.clear()
    print('enemy party count/species', s.peek(0xD89C), hex(s.peek(0xD89D)), 'link partner name', text(s.peek(0xD887,11)))
    before=s.party()
    pick_and_trade(s, 2); s.show()
    s.until('completed', frames=8000); s.show(); print(p.events); p.events.clear()
    s.until('CANCEL', frames=1500)
    after=s.party()
    print('before',[text(x['nick']) for x in before]); print('after ',[text(x['nick']) for x in after])
    got=after[-1]; want=block[11+8:11+8+44]
    print('mon bytes identical:',got['mon']==want,' OT',text(got['ot']),' nick',text(got['nick']))
    print('tightest gap between bytes: %.0f us, late replies: %d, bytes: %d'%(s.margin,s.late,s.n))
