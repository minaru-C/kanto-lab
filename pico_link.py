"""Load Pokemon onto the trade Pico from the Mac.

The web pages use send() and status(). From a terminal:
    python3 pico_link.py          what the Pico is doing right now
    python3 pico_link.py wires    check the wiring to the Game Boy
"""
import pathlib
import sys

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
    OFFER.write_bytes(block)                # the Pico cannot tell us later which one it has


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


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["wires"]:
            check_wires()
        else:
            loaded, trades, message = status()
            print(f"Pokemon loaded: {'yes' if loaded else 'no'}. Trades: {trades}. Now: {message}.")
    except (ConnectionError, ValueError) as e:
        sys.exit(f"Problem: {e}")
