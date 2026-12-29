"""Wi-Fi for the web page (web.py): the Pico's own network, or the one at home.

`python3 pico_link.py wifi` shows which one it is and how to get in, and changes it. The Pico makes up the password of its
own network when it starts for the first time.
"""
import json
import os

import network
from time import ticks_diff, ticks_ms

FILE = "wifi.json"                      # {"use": "own", "home" or "off", "own": [name, password], "home": [name, password]}
HOST = "kantolab"                       # so its address is also http://kantolab.local
WPA2 = 0x00400004                       # with AES only. MicroPython has no name for it
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"     # none that look alike
AGAIN = 10000                           # ms between two tries to get into the network at home
GIVE_UP = 40000                         # ms until the Pico makes its own network, because it never got into that one


def read():
    """What is in FILE. A new one if there is none."""
    try:
        with open(FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        password = "".join(LETTERS[b % len(LETTERS)] for b in os.urandom(10))
        settings = {"use": "own", "own": ["Kanto Lab", password], "home": None}
        write(settings)
        return settings


def write(settings):
    with open(FILE, "w") as f:
        json.dump(settings, f)


def change(settings, sent):
    """Keep new settings for the next start. sent: {"use": ...}, with "name" and "password" for a new network."""
    use = sent["use"]
    if use not in ("own", "home", "off"):
        raise ValueError("there is no such setting")
    if "name" in sent:
        name, password = sent["name"], sent["password"]
        if not 1 <= len(name.encode()) <= 32:
            raise ValueError("the name of a network has 1 to 32 letters")
        if not 8 <= len(password) <= 63 and (password or use == "own"):
            raise ValueError("a Wi-Fi password has 8 to 63 letters")
        settings[use] = [name, password]
    if use != "off" and not settings[use]:
        raise ValueError("which network?")
    settings["use"] = use
    write(settings)


class Wifi:
    """Starting it takes a second or two, in which the Pico does nothing else."""

    def __init__(self):
        self.settings = read()
        self.use = self.settings["use"]
        self.net, self.been_in, self.restart = None, False, False
        network.hostname(HOST)
        if self.use == "own":
            self.open()
        elif self.use == "home":
            self.net = net = network.WLAN(network.WLAN.IF_STA)
            net.active(True)
            net.config(pm=network.WLAN.PM_NONE)         # answer at once, and not only every tenth of a second
            self.since = ticks_ms()
            self.join()

    def open(self):
        """Make our own network."""
        name, password = self.settings["own"]
        self.net = net = network.WLAN(network.WLAN.IF_AP)
        net.config(ssid=name, key=password, security=WPA2)
        net.active(True)
        net.config(pm=network.WLAN.PM_NONE)

    def join(self):
        name, password = self.settings["home"]
        self.tried = ticks_ms()
        try:
            self.net.connect(name, password or None)
        except OSError:                                 # it tries again later
            pass

    def work(self):
        """Stay in the network at home. Call it now and then, when the Game Boy is quiet."""
        if self.use != "home" or self.net.isconnected():
            self.been_in = True
            return
        if not self.been_in and ticks_diff(ticks_ms(), self.since) > GIVE_UP:
            self.net.active(False)
            self.use = "own"                            # until the next start
            self.open()
        elif ticks_diff(ticks_ms(), self.tried) > AGAIN:
            self.join()

    def change(self, sent):
        """New settings, for the next start"""
        change(self.settings, sent)
        self.restart = True

    def address(self):
        return self.net.ifconfig()[0] if self.net else "0.0.0.0"

    def names(self):
        return self.address(), HOST + ".local", HOST

    def status(self):
        """For the computer on the USB cable. It does not get the password of the network at home."""
        own = self.settings["own"]
        return json.dumps({"use": self.settings["use"], "now": self.use, "own": own, "address": self.address(),
                           "home": (self.settings["home"] or [None])[0], "in": self.use == "own" or bool(self.net and self.net.isconnected())})
