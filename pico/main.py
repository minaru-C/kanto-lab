"""Pokemon Gen 1 trade and battle partner for a Raspberry Pi Pico 2 / Pico 2 W (MicroPython).

Wiring, through the 3.3 V side of the level shifter:
    GP0 <- A1 <- Game Boy SO   data from the Game Boy
    GP1 -> A2 -> Game Boy SI   data to the Game Boy
    GP2 <- A4 <- Game Boy clock

Runs by itself at power-up. The Mac sends it one-line commands over USB (see command()), and the page that it serves
over Wi-Fi (see web.py) sends the same ones.
After editing, copy the files in this folder to the Pico and restart it:
    python3 -m mpremote cp pico/*.py pico/engine.bin pico/page.gz : + reset
"""
import gc
import json
import select
import sys
import time

import rp2
from machine import Pin, disable_irq, enable_irq, mem32, reset

from gen1_battle import Battle, BATTLE
from gen1_duel import Opponent, check_team
from gen1_gauntlet import Gauntlet
from gen1_teams import Stock

SI, SO, CLK = 0, 1, 2
SAVED = "pokemon.bin"                   # last Pokemon loaded, so the Pico also works without the Mac
TEAM = "team.bin"                       # the same for the team it battles with
THINK = "think.txt"                     # and for how much the AI thinks
PULL = rp2.asm_pio_encode("pull(noblock)", 0)
GPIO_IN = 0xD0000004                    # register holding the level of every pin
PATIENCE = 60000                        # ms the player waits for our choice before we run from the battle
CLEAN = 1000                            # ms between two memory clean-ups when the Game Boy does not leave a long pause


@rp2.asm_pio(out_init=rp2.PIO.OUT_HIGH, in_shiftdir=rp2.PIO.SHIFT_LEFT, out_shiftdir=rp2.PIO.SHIFT_LEFT,
             autopush=True, push_thresh=8, pull_thresh=8)
def link_slave():
    # "pin" is the clock. It idles high; data changes on the falling edge and is read on the rising edge.
    wrap_target()
    label("idle")
    jmp(pin, "idle")                    # wait for the first falling edge of a byte
    pull(noblock)                       # take the queued reply, or X (0xFE, "no data") if we are late
    label("bit")
    out(pins, 1)
    label("low")
    jmp(pin, "sample")
    jmp("low")
    label("sample")
    in_(pins, 1)                        # the 8th bit hands the byte to Python
    jmp(not_osre, "more")
    jmp("idle")
    label("more")
    set(y, 31)
    label("high")
    jmp(pin, "still_high")
    jmp("bit")
    label("still_high")
    jmp(y_dec, "high")[11]              # high for 200 us mid-byte: that was noise, start over
    mov(isr, null)
    wrap()


class Link:
    """The link port: whole bytes in and out, with the PIO handling the individual bits."""

    def __init__(self, si, so, clk):
        self.pins = si, so, clk

    def start(self, reply):
        si, so, clk = self.pins
        Pin(si, Pin.IN, Pin.PULL_UP)
        Pin(clk, Pin.IN, Pin.PULL_UP)
        self.sm = sm = rp2.StateMachine(0, link_slave, freq=2_000_000,
                                        in_base=Pin(si), out_base=Pin(so), jmp_pin=Pin(clk))
        sm.put(0xFE, 24)
        sm.exec("pull()")
        sm.exec("mov(x, osr)")
        sm.put(reply, 24)
        sm.active(1)
        self.last = None                # the last byte the Game Boy sent

    def stop(self):
        self.sm.active(0)
        Pin(self.pins[1], Pin.IN, Pin.PULL_UP)

    def answer(self, trade):
        """Receive one byte and queue the reply. The Game Boy allows about 340 us for this."""
        sm = self.sm
        self.last = b = sm.get()
        reply = trade.on_byte(b)
        if not trade.busy:
            while sm.tx_fifo():         # an earlier reply came too late to be sent: drop it
                sm.exec(PULL)
        sm.put(reply, 24)


def count_pulses(link, seconds=30):
    """Count falling edges on each wire while the Cable Club attendant looks for a partner.

    All three wires idle high, so a wire that is never high gets -1 instead, straight away.
    """
    link.stop()
    masks = [1 << p for p in link.pins]
    high = 0
    for _ in range(50):
        high |= mem32[GPIO_IN]
        time.sleep_ms(1)
    falls = [0 if high & m else -1 for m in masks]
    if -1 in falls:
        return falls
    last = mem32[GPIO_IN]
    end = time.ticks_add(time.ticks_ms(), seconds * 1000)
    counting = False
    while time.ticks_diff(end, time.ticks_ms()) > 0:
        now = mem32[GPIO_IN]
        down = last & ~now
        last = now
        if down:
            for i in range(3):
                if down & masks[i]:
                    falls[i] += 1
            if not counting and sum(falls) > 20:
                counting = True
                end = time.ticks_add(time.ticks_ms(), 1000)
    return falls


def saved(name):
    """What is in a file on the Pico, or None."""
    try:
        with open(name, "rb") as f:
            return f.read()
    except OSError:
        return None


def command(line, link, trade, opponent, stock, gauntlet, wifi=None):
    """Run one command from the Mac or the page and return the answer."""
    word, _, arg = line.partition(" ")
    if word == "LOAD":                  # trainer name + trade block, as hex
        block = bytes.fromhex(arg)
        trade.load(block)
        with open(SAVED, "wb") as f:
            f.write(block)
        return "OK loaded"
    if word == "OFFER":                 # what it offers for a trade, in the same form as LOAD
        return "OK " + (trade.offer or b"").hex()
    if word == "STATUS":
        return "OK %d %d %s" % (trade.trade_tx is not None, trade.trades, trade.message)
    if word == "TEAM":                  # our team for battles, in the same form as LOAD
        block = bytes.fromhex(arg)
        check_team(block)
        trade.load_team(block)
        stock.stop()
        gauntlet.stop()
        if saved(TEAM) != block:
            with open(TEAM, "wb") as f:
                f.write(block)
        return "OK team loaded"
    if word == "STORE":                 # a part of a file with teams: where it goes, and the bytes
        at, _, part = arg.partition(" ")
        stock.write(int(at), bytes.fromhex(part))
        return "OK"
    if word == "STORED":                # that was all of it
        stock.swap()
        return "OK"
    if word == "STOCK":                 # bring stored teams: size and level (0: like the player), and the player's
        size, level, theirs, top = [int(x) for x in arg.split()]
        teams = stock.use(size, level, (theirs, top))
        gauntlet.stop()
        return "OK %d %d" % (teams.count, teams.think)      # how many, and the skill that belongs to them
    if word == "GAUNTLET":              # GO: play it from where the player was, NEW: from the start. Without either, only look
        if arg:
            gauntlet.go(arg == "NEW")
            stock.stop()
        return "OK " + gauntlet.status()
    if word == "THINK":                 # how many times the AI plays the battle out before each choice
        n = int(arg)
        if not 1 <= n <= 10000:
            raise ValueError("think from 1 to 10000 battles ahead")
        opponent.think = n
        if saved(THINK) != arg.encode():
            with open(THINK, "wb") as f:
                f.write(arg.encode())
        return "OK thinking %d battles ahead" % n
    if word == "GAME":                  # battle number, is it still going, every swap so far
        return "OK %d %d %s" % (trade.battles, trade.state == BATTLE, bytes(trade.log).hex())
    if word == "BATTLE":                # what it takes to follow the last battle, also after it: its number, what the Game
        return "OK %d %s %s" % (opponent.number, opponent.raw.hex(), opponent.team.hex())     # Boy sent before it, our team
    if word == "PARTIES":               # what the Game Boy sent when it sat down last, also for a trade
        return "OK " + bytes(trade.rx[:trade.count]).hex()
    if word == "OURS":                  # the team we battle with
        return "OK " + (trade.team or b"").hex()
    if word == "WIRES":
        falls = count_pulses(link)
        link.start(trade.first)
        return "OK %d %d %d" % tuple(falls)
    if word == "WIFI":                  # how to get to the page, or new settings for that, see wifi.change()
        if not wifi:
            raise ValueError("this Pico has no Wi-Fi, or it did not start")
        if arg:
            if trade.state == BATTLE:
                raise ValueError("a battle is going on")
            wifi.change(json.loads(arg))        # the Pico restarts in a moment
        return "OK " + wifi.status()
    return "ERR unknown command"


def start_wifi(run):
    """(Wifi, Web), or None for what does not work. The Pico can do without them."""
    wifi = web = None
    try:
        from wifi import Wifi
        wifi = Wifi()
        if wifi.net:
            from web import Web
            web = Web(run, wifi.names)
    except Exception as e:
        print("ERR no web page:", e)
    return wifi, web


def main():
    trade = Battle()
    for load, name in ((trade.load, SAVED), (trade.load_team, TEAM)):
        block = saved(name)
        if block:
            try:
                load(block)
            except ValueError as e:
                print("ERR", name, e)
    from pico_engine import Engine
    opponent = Opponent(trade, Engine("engine.bin"), int(saved(THINK) or 3000))
    stock, gauntlet = Stock(trade, opponent), Gauntlet(trade, opponent)
    link = Link(SI, SO, CLK)
    run = lambda line: command(line, link, trade, opponent, stock, gauntlet, wifi)
    wifi, web = start_wifi(run)         # before the link, because it takes a second or two
    link.start(trade.first)

    usb = select.poll()
    usb.register(sys.stdin, select.POLLIN)
    char = bytearray(1)
    line = bytearray()
    last = asked = cleaned = time.ticks_ms()
    keepers = stock, gauntlet           # made here and not in the loop, where it would use up the memory
    litter = False                      # is there something to clean up?
    irq = None                          # how to turn the interrupts on again, while they are off
    gc.disable()                        # a collection could make us miss a byte, so only collect when idle
    while True:
        if link.sm.rx_fifo():
            link.answer(trade)
            last = time.ticks_ms()
            continue
        quiet = time.ticks_diff(time.ticks_ms(), last)
        # After a few zeros a data block can start, without any other sign. In one, a byte waits 340 us for its answer, and
        # Wi-Fi can take longer than that for what it has just heard. So it has to wait, for a second at most.
        urgent = trade.busy or quiet < 100 and link.last == 0
        if urgent and irq is None:
            irq = disable_irq()
        elif irq is not None and not urgent:
            enable_irq(irq)
            irq = None
        if trade.busy:
            if quiet > 500:
                trade.abort()
                link.start(trade.first)
            continue
        # Now the Game Boy sends a byte 60 times a second at most, so there is time to think.
        opponent.work()
        if quiet < 3 or urgent:
            continue

        # Between bytes there is time for the next team, for the Mac, and for the page. But only for one thing at a time:
        # the next byte can come after 15 ms, and a clean-up alone takes 7.
        if litter or time.ticks_diff(time.ticks_ms(), cleaned) > CLEAN:
            gc.collect()
            cleaned = time.ticks_ms()
            litter = False
            continue
        for keeper in keepers:          # one of them at most is on
            try:
                if keeper.work():
                    gc.collect()
            except Exception as e:      # the Pico still has its last team
                keeper.on = False
                trade.message = "no new team: %s" % e
        if not trade.waiting:
            asked = time.ticks_ms()
        elif time.ticks_diff(time.ticks_ms(), asked) > PATIENCE:
            trade.run()                 # something is wrong, and the game would wait forever
        for _ in usb.ipoll(0):
            sys.stdin.buffer.readinto(char)
            if char[0] not in b"\r\n":
                line.append(char[0])
            elif line:
                try:
                    print(run(line.decode()))
                except Exception as e:
                    print("ERR", e)
                line = bytearray()
                litter = True           # while the game waits, the link is never quiet for long
        try:
            if web and web.work():
                litter = True
        except Exception:               # such as no memory left. The game matters more than the page
            web.clear()
            litter = True
        if quiet > 200:
            litter = True
            if wifi:
                wifi.work()
                if wifi.restart:
                    time.sleep_ms(200)  # so that the answer still gets out
                    reset()
            last = time.ticks_ms()
            link.last = None            # that zero was not the start of anything


if __name__ == "__main__":
    main()
