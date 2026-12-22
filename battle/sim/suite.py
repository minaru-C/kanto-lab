import random, traceback
from trade_test import *
MON=lambda b: b[19:63]
def done(s): s.until('completed', frames=9000); s.until('CANCEL', frames=1500); s.run(30)
def full(block, slot=0, latency=60, sav=None):
    s,p=new(block,latency,sav); enter_trade_center(s); sit(s); pick_and_trade(s,slot); done(s); return s,p
def names(s): return [text(x['nick']) for x in s.party()]
results=[]
def case(f):
    try: r=f(); results.append(True); print('PASS',f.__doc__,'|',r)
    except Exception as e: results.append(False); print('FAIL',f.__doc__,'|',type(e).__name__,e); traceback.print_exc(limit=3)

def fe():
    "0xFE bytes in the Pokemon (patch list) survive the trip"
    b=build('Dragonite',100,ot_id=0xFEFE,ev=0xFEFE,dv=(15,14,15,14)); n=MON(b).count(0xFE); assert n>=14,n
    s,p=full(b,1); got=s.party()[-1]; assert got['mon']==MON(b),(got['mon'].hex(),MON(b).hex()); return f'{n} FE bytes delivered intact'
def naive():
    "control: the same Pokemon WITHOUT a patch list is corrupted (proves the test can fail)"
    b=build('Dragonite',100,ot_id=0xFEFE,ev=0xFEFE,dv=(15,14,15,14)); s,p=new(b)
    p.tx_party=bytes([0xFD]*7)+b+bytes(64); p.trade_tx=(p.tx_party,p.tx_patch); enter_trade_center(s)
    try: sit(s); bad = s.peek(0xD8A4,44)!=MON(b)
    except AssertionError: bad=True
    assert bad; return 'corrupted as expected'
def decline():
    "cancel at the confirm prompt, then trade anyway"
    b=build(); s,p=new(b); enter_trade_center(s); sit(s); pick_and_trade(s,1,accept=False); s.until('canceled',frames=900); s.run(160)
    before=names(s); s.until('CANCEL'); pick_and_trade(s,0); done(s); assert names(s)[-1]=='MEW' and len(names(s))==len(before); assert 'trade declined on the Game Boy' in s.messages; return s.messages[-5:]
def leave_and_return():
    "cancel out of the menu, sit down again, trade"
    b=build(); s,p=new(b); enter_trade_center(s); sit(s)
    for _ in range(5): s.press(DOWN,4,10)
    s.press(DOWN,4,10); s.press(A,6,10); s.run(200); assert not s.sees('CANCEL'),s.show()
    sit(s); pick_and_trade(s,2); done(s); assert names(s)[-1]=='MEW'; return s.messages[2:5]
def twice():
    "two trades back to back, new Pokemon loaded in between"
    b=build(); c=build('Gengar',60,ot='ASH'); s,p=new(b); enter_trade_center(s); sit(s); pick_and_trade(s,0)
    s.until('Waiting|completed',frames=600); p.load(c); done(s); pick_and_trade(s,0); done(s); n=names(s); assert n[-2:]==['MEW','GENGAR'] and p.trades==2,n; return n
def power_cut():
    "Game Boy switched off mid-transfer, then reconnects to the same partner"
    b=build(); s,p=new(b); enter_trade_center(s); s.press(RIGHT,8,20); s.press(A,4,20)
    while p.state!=gt.PARTY or p.n<200: s.run(1)
    s.close(); p.abort(); m=p.message; s=to_counter(Sim(pokecenter_save(),p)); enter_trade_center(s); sit(s); pick_and_trade(s,3); done(s); assert names(s)[-1]=='MEW'; return m
def evolve():
    "trade evolutions still trigger"
    out=[]
    for a,z in (('Kadabra','ALAKAZAM'),('Machoke','MACHAMP'),('Graveler','GOLEM'),('Haunter','GENGAR')):
        s,p=full(build(a,40)); n=names(s)[-1]; out.append(n); assert n==z,n
    return out
def empty():
    "nothing loaded: attendant turns you away, no hang"
    p=gt.Trade(); s=to_counter(Sim(pokecenter_save(),p)); s.press(A,4,30); s.until('reserved',press=A,every=20); return s.messages
def restarted():
    "Pico restarted while the player is already in the Trade Center"
    b=build(); s,p=new(b); enter_trade_center(s); q=gt.Trade(); q.load(b); s.partner=q; s.fifo=[(0,q.first)]; sit(s); pick_and_trade(s,0); done(s); assert names(s)[-1]=='MEW'; return s.messages[-1]
def blank():
    "trainer name left empty, as the UI does by default"
    b=build(ot=''); s,p=full(b); got=s.party()[-1]; assert got['mon']==MON(b) and text(got['ot'])=='' ; return 'ok'
def latency():
    "slow replies, constant delay"
    out=[]
    for us in (150,250,330): s,p=full(build(),latency=us); assert s.party()[-1]['mon']==MON(build()); out.append(f'{us}us late={s.late}')
    return out
def hiccup():
    "occasional 1.5 ms stalls (one in each block)"
    b=build('Dragonite',100,ot_id=0xFEFE); 
    for seed in range(6):
        rnd=random.Random(seed); marks={gt.RANDOM:rnd.randrange(2,12),gt.PARTY:rnd.randrange(1,400),gt.PATCH:rnd.randrange(1,150)}; seen={}
        def lat(s):
            st=s.partner.state; seen[st]=seen.get(st,0)+1; return 1500 if marks.get(st)==seen[st] else 60
        s,p=full(b,0,latency=lat); assert s.party()[-1]['mon']==MON(b),seed; assert s.late>=1
    return 'six random placements, all delivered intact'
if __name__=="__main__":
  for f in (fe,naive,decline,leave_and_return,twice,power_cut,evolve,empty,restarted,blank,latency,hiccup): case(f)
if __name__=="__main__": print(sum(results),'of',len(results),'passed')
