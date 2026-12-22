from gbsim import *
from collections import Counter
def to_counter(s):
    s.run(600)
    for i in range(40):
        s.press(START,4,20)
        if s.sees('CONTINUE'): break
    s.press(A,4,60)
    L.gb_poke(s.g,0xD367,s.peek(0xD367)&0x7F)   # make LoadMapHeader read the new map's header from ROM
    s.press(A,4,200)
    s.press(UP,6,20)
    return s
if __name__=='__main__':
    s=to_counter(Sim(pokecenter_save(),None))
    print('standing at',s.peek(0xD362),s.peek(0xD361))
    s.log.clear(); s.n=0
    s.press(A,4,30); s.show()
    for i in range(12):
        s.press(A,4,40)
        if s.log: break
    s.run(120)
    print('bytes GB clocked out, no partner:',Counter(hex(o) for _,o,_ in s.log),'frames',s.log[0][0],'..',s.log[-1][0])
    s.show()
