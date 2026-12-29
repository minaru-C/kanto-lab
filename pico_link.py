"""Load Pokemon onto the trade Pico from the Mac.

The web pages use send() and status(). From a terminal:
    python3 pico_link.py          what the Pico is doing right now
    python3 pico_link.py wires    check the wiring to the Game Boy
    python3 pico_link.py wifi     how a phone, tablet or computer gets to the page on the Pico itself
    python3 pico_link.py wifi home, wifi own, wifi off      use the Wi-Fi at home, the Pico's own, or none
"""
import getpass
import json
import pathlib
import sys
import time

import serial
from serial.tools import list_ports


BUSY = "the Pico was unplugged or is busy with another program"
OFFER = pathlib.Path(__file__).parent / "last_offer.bin"    # the Pokemon this computer put on the Pico last


class Pico:
    """A connection to the Pico. No other program can use it until this one is closed."""

    def __init__(self, timeout=5):
        ports = [p.device for p in list_ports.comports() if p.vid == 0x2E8A]
        if not ports:
            raise ConnectionError("no Pico found on USB")
        try:
            self.port = serial.Serial(ports[0], timeout=timeout, exclusive=True)
        except serial.SerialException as e:
            raise ConnectionError(BUSY) from e

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.port.close()

    def ask(self, command):
        """Send one command and return the answer."""
        try:
            self.port.reset_input_buffer()
            self.port.write(command.encode() + b"\n")
            while line := self.port.readline():     # empty once the timeout runs out
                answer = line.decode(errors="replace").strip()
                if answer.startswith("OK"):
                    return answer[3:]
                if answer.startswith("ERR"):
                    raise ValueError(answer[4:])
        except (serial.SerialException, OSError) as e:
            raise ConnectionError(BUSY) from e
        raise ConnectionError("the Pico is not answering, try unplugging it and plugging it back in")


def ask(command, timeout=5):
    """Connect, send one command to the Pico and return its answer."""
    with Pico(timeout) as pico:
        return pico.ask(command)


def send(trade_block, trainer_name, ask=ask):
    """Load a Pokemon: the 404 bytes from generate_trade_block and the 11 from get_TRAINER_name.

    The trainer name is also who the Game Boy shows as your link partner.
    """
    block = bytes(trainer_name) + bytes(trade_block)
    ask("LOAD " + block.hex())
    OFFER.write_bytes(block)                # an older program on the Pico cannot tell us later which one it has


def status():
    """Return (is a Pokemon loaded, trades completed, latest news) from the Pico."""
    loaded, trades, message = ask("STATUS").split(" ", 2)
    return loaded == "1", int(trades), message


def check_wires():
    """Work out which wire is which from the signals the Game Boy sends.

    While the Cable Club attendant looks for a partner, the Game Boy sends 0x01 about 60 times a
    second: 8 pulses per byte on its clock, 1 on its data-out, and none on its data-in.
    """
    print("Talk to the Cable Club attendant on the Game Boy now (waiting up to 30 seconds)...")
    pulses = dict(zip(("GP0", "GP1", "GP2"), map(int, ask("WIRES", timeout=35).split())))
    stuck = [pin for pin, n in pulses.items() if n < 0]
    if stuck:
        print(f"{' and '.join(stuck)} stuck at 0 V. Is the Game Boy on? Its clock wire sits at 0 V while it is off. "
              "If it is on, check for a short to GND.")
        return
    print("Pulses seen:", ", ".join(f"{pin} {n}" for pin, n in pulses.items()))
    clock, data, quiet = sorted(pulses, key=pulses.get, reverse=True)
    if not pulses[clock]:
        print("Nothing heard. The Game Boy only sends while the Cable Club attendant looks for a partner, so this "
              "is normal anywhere else. If you were talking to the attendant, check GND and the link cable wires.")
    elif pulses[clock] < 100:
        print("No clock from the Game Boy. Check GND, LV (3.3 V), HV (5 V) and the clock wire.")
    elif clock != "GP2":
        print(f"The Game Boy's clock is arriving on {clock}. It should be on GP2 (A4).")
    elif not pulses[data]:
        print("The clock works, but no data is arriving from the Game Boy. Check its data-out wire to B1.")
    elif data != "GP0":
        print("The two data wires are swapped. Swap A1 and A2.")
    else:
        print("The clock and the Game Boy's data-out are wired correctly.")


def show_wifi():
    """Say how to get to the page."""
    wifi = json.loads(ask("WIFI"))
    if wifi["now"] == "off":
        print("The Pico's Wi-Fi is off.")
        return
    if wifi["now"] == "own":
        if wifi["use"] == "home":
            print(f"The Pico did not get into {wifi['home']!r}, so it made its own network. Is the password right? "
                  "It only sees 2.4 GHz networks.")
        name, password = wifi["own"]
        print(f"1. On the phone, tablet or computer, join the Wi-Fi network {name!r}. Password: {password}")
        print("   This network has no internet. If the device asks, stay connected to it.")
        print(f"2. The page opens by itself. If it does not, or to keep your battles, open http://{wifi['address']} in the browser.")
    elif wifi["in"]:
        print(f"The Pico is in the Wi-Fi network {wifi['home']!r}. On a device in the same network, "
              f"open http://{wifi['address']} or http://kantolab.local in the browser.")
    else:
        print(f"The Pico is trying to get into {wifi['home']!r}. Ask again in a moment.")


def set_wifi(use):
    """Change the Wi-Fi settings. The Pico restarts for that, and keeps everything it has stored."""
    settings = {"use": use}
    if use == "home":
        settings["name"] = input("Name of your Wi-Fi network: ").strip()
        settings["password"] = getpass.getpass("Its password (not shown, only stored on the Pico): ")
    ask("WIFI " + json.dumps(settings))
    print("The Pico restarts...")
    end = time.time() + 60
    time.sleep(4)
    while True:                             # until it is back, and in the network or on its own
        try:
            wifi = json.loads(ask("WIFI"))
            if wifi["use"] == use and (use == "off" or wifi["in"]):
                break
        except (ConnectionError, ValueError):
            pass
        if time.time() > end:
            raise ConnectionError("the Pico did not come back. Unplug it and plug it back in, then try 'pico_link.py wifi'")
        time.sleep(1)
    show_wifi()


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["wires"]:
            check_wires()
        elif sys.argv[1:] == ["wifi"]:
            show_wifi()
        elif sys.argv[1:2] == ["wifi"] and sys.argv[2:] in (["own"], ["home"], ["off"]):
            set_wifi(sys.argv[2])
        elif sys.argv[1:]:
            sys.exit(__doc__.strip())
        else:
            loaded, trades, message = status()
            print(f"Pokemon loaded: {'yes' if loaded else 'no'}. Trades: {trades}. Now: {message}.")
    except (ConnectionError, ValueError) as e:
        if str(e) == "unknown command":
            e = "the program on the Pico is too old for this. Copy all of it to the Pico again"
        sys.exit(f"Problem: {e}")
