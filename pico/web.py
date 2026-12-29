"""The web page that the Pico serves by itself, for phones, tablets and computers.

The page does its thinking in the browser. It sends the Pico the same one-line commands as pico_link.py does over USB:
POST /ask with a list such as ["STATUS", "GAME"], and a list with the answers comes back.

The Game Boy comes first, so work() only does a small piece at a time. The answers are small too: the Pico has 8 KB for
everything that is on its way, and when that is full, sending stops the whole program. So / is only a short page that
gets the real one (page.gz, made by battle/make_page.py) in parts.

A phone that joins a network looks for a page it knows, to see if there is internet. In the Pico's own network every name
leads to the Pico, and it sends the phone on to its page. So the phone opens that by itself, like the page of a hotel.
"""
import json
import os
import socket
from errno import EAGAIN
from select import POLLIN, poll
from time import ticks_diff, ticks_ms

COMMANDS = ("STATUS", "OFFER", "LOAD", "GAME", "BATTLE", "PARTIES", "OURS", "TEAM", "THINK", "STORE", "STORED", "STOCK", "GAUNTLET")
GUESTS = 3                              # at the same time. There is room for 5, and closed ones need some of it for a while
LIMIT = 4000                            # bytes in a request
PACKET = 800                            # bytes to send in one go
PART = 2400                             # bytes in a part of the page
PATIENCE = 5000                         # ms for a request and its answer
ICON = "icon.png"                       # for the home screen

START = """<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kanto Lab</title><link rel="apple-touch-icon" href="/icon.png"><style>body{margin:0;height:90vh;display:grid;place-items:center;font:18px system-ui,sans-serif;color-scheme:light dark}</style>
<p id="news">Kanto Lab</p><script>
(async () => {
  const count = %d, version = '%s', parts = [], news = document.getElementById('news');
  for (let i = 0, tries = 0; i < count;) {
    try {
      const part = await fetch('/page?' + version + '-' + i);
      if (!part.ok) throw 0;
      parts.push(await part.arrayBuffer());
      i++; tries = 0; news.textContent = 'Kanto Lab ' + Math.round(100 * i / count) + '%%';
    } catch (e) {
      if (++tries > 8) { news.textContent = 'The Pico does not answer. Load this page again.'; return; }
      await new Promise(done => setTimeout(done, 200 * tries));
    }
  }
  try {
    const page = await new Response(new Blob(parts).stream().pipeThrough(new DecompressionStream('gzip'))).text();
    document.open(); document.write(page); document.close();
  } catch (e) { news.textContent = 'This browser is too old for Kanto Lab. ' + e; }
})();
</script></html>"""
SAFE = ("X-Content-Type-Options: nosniff\r\nX-Frame-Options: DENY\r\nContent-Security-Policy: default-src 'none'; "
        "script-src 'unsafe-inline' 'wasm-unsafe-eval'; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'\r\n")


def reply(body, kind="application/json", status="200 OK", keep="no-store", more=""):
    return ("HTTP/1.1 %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nCache-Control: %s\r\n%sConnection: close\r\n\r\n"
            % (status, kind, len(body), keep, more)).encode() + body


def refuse(why, status="400 Bad Request"):
    return reply(json.dumps({"error": why}).encode(), status=status)


def lead(question, address):
    """The answer to a DNS question: every name is at our address. None if it is not a question."""
    if len(question) < 17 or question[2] & 0xF8 or question[4:6] != b"\0\1":
        return None
    end = 12
    while question[end]:                        # the parts of the name, each with its length in front
        end += question[end] + 1
    end += 5
    if end > len(question):
        return None
    known = question[end - 4:end] == b"\0\1\0\1"      # the other kinds of addresses do not exist here
    answer = bytes((question[2] | 0x84, 0x80, 0, 1, 0, known, 0, 0, 0, 0))
    if known:                                   # for 10 seconds, so that nobody remembers it in another network
        address = b"\xc0\x0c\0\1\0\1\0\0\0\x0a\0\4" + bytes([int(n) for n in address.split(".")])
    return question[:2] + answer + question[12:end] + (address if known else b"")


class Guest:
    """One connection. It gets one answer."""

    def __init__(self, sock):
        self.sock, self.since = sock, ticks_ms()
        self.heard = b""
        self.todo, self.said = None, []         # commands, and the answers so far
        self.answer = None
        self.sent = 0


class Web:
    def __init__(self, run, wifi, port=80, page="page.gz", names=53):
        """run(line) answers a command. names: the port for questions about names"""
        self.run, self.wifi, self.page = run, wifi, page
        size = os.stat(page)[6]
        self.parts = (size + PART - 1) // PART
        with open(page, "rb") as f:
            f.seek(size - 8)
            self.version = "".join("%02x" % b for b in f.read(4))       # the checksum at the end of every .gz
        self.guests = []
        self.door = door = socket.socket()
        door.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        door.bind(socket.getaddrinfo("0.0.0.0", port)[0][-1])
        door.listen(4)
        door.setblocking(False)
        self.poll = poll()
        self.poll.register(door, POLLIN)
        self.led = 0                            # answers about names
        self.names = None
        try:
            desk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            desk.bind(socket.getaddrinfo("0.0.0.0", names)[0][-1])
            desk.setblocking(False)
            self.poll.register(desk, POLLIN)
            self.names = desk
        except OSError as e:                    # the page still works, it only does not open by itself
            print("ERR no names:", e)

    def work(self):
        """Do the next small piece of work. Returns True after an answer or a goodbye, which leave some garbage behind."""
        for guest in self.guests:
            if ticks_diff(ticks_ms(), guest.since) > PATIENCE:
                return self.leave(guest)
            if guest.answer:
                return self.speak(guest)
            if guest.todo is not None:
                return self.think(guest)
        asked = False
        for sock, _ in self.poll.ipoll(0):
            if sock is self.door:
                self.welcome()
                return False
            if sock is self.names:
                asked = True                    # guests come first: some apps never stop asking
            for guest in self.guests:
                if guest.sock is sock:
                    return self.hear(guest)
        return asked and self.guide()

    def guide(self):
        """Answer a question about a name. There can be many at once, so only clean up after some of them."""
        try:
            question, who = self.names.recvfrom(512)
            answer = self.wifi.use == "own" and lead(question, self.wifi.address())
            if answer:
                self.names.sendto(answer, who)
        except (OSError, IndexError):           # it has gone, or it is not a question
            pass
        self.led += 1
        return self.led % 16 == 0

    def welcome(self):
        try:
            sock = self.door.accept()[0]
        except OSError:                         # gone already
            return
        if len(self.guests) >= GUESTS:          # browsers also open connections that they may never use
            silent = [guest for guest in self.guests if not guest.heard]
            self.leave((silent or self.guests)[0])
        sock.setblocking(False)
        self.guests.append(Guest(sock))
        self.poll.register(sock, POLLIN)

    def leave(self, guest):
        self.guests.remove(guest)
        self.poll.unregister(guest.sock)
        guest.sock.close()
        return True

    def clear(self):
        """Send everybody away."""
        while self.guests:
            self.leave(self.guests[0])

    def hear(self, guest):
        try:
            data = guest.sock.recv(PACKET)
        except OSError:
            data = b""
        guest.heard += data
        if not data or len(guest.heard) > LIMIT:
            return self.leave(guest)
        head, end, body = guest.heard.partition(b"\r\n\r\n")
        if not end:
            return False
        try:
            lines = head.decode().split("\r\n")
            method, path, _ = lines[0].split(" ")
            fields = {}
            for line in lines[1:]:
                name, _, value = line.partition(":")
                fields[name.lower()] = value.strip()
            if len(body) < int(fields.get("content-length", "0")):
                return False
            guest.answer = self.find(guest, method, path, fields, body)
        except Exception as e:                  # whatever they sent, the Pico goes on
            guest.answer = refuse(str(e))
        guest.heard = b"-"
        return True

    def think(self, guest):
        """Run one command, or pack the answers. All at once would take longer than the Game Boy waits for its next byte."""
        if len(guest.said) < len(guest.todo):
            guest.said.append(self.command(guest.todo[len(guest.said)]))
            return False
        guest.answer = reply(json.dumps(guest.said).encode())
        return True

    def speak(self, guest):
        try:
            guest.sent += guest.sock.send(guest.answer[guest.sent:guest.sent + PACKET])
        except OSError as e:
            return e.errno != EAGAIN and self.leave(guest)
        return guest.sent >= len(guest.answer) and self.leave(guest)

    def find(self, guest, method, path, fields, body):
        """The answer, or None after noting commands for think()."""
        # Other web pages in the same browser must not get in: they cannot come under our name, and not send JSON here
        if fields.get("host", "").split(":")[0].lower() not in self.wifi.names():
            if method == "GET" and self.wifi.use == "own":      # a phone looks for the internet
                return reply(b"Kanto Lab", "text/plain", "302 Found", more="Location: http://%s/\r\n" % self.wifi.address())
            return refuse("this is not the address of the Pico", "403 Forbidden")
        path, _, ask = path.partition("?")
        if method == "POST" and path == "/ask":
            if fields.get("content-type") != "application/json":
                return refuse("this is not from the page", "403 Forbidden")
            lines = json.loads(body)
            if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
                return refuse("this is not a list of commands")
            guest.todo = lines
            return None
        if method == "GET" and path == "/":
            return reply((START % (self.parts, self.version)).encode(), "text/html; charset=utf-8", more=SAFE)
        if method == "GET" and path == "/icon.png":
            with open(ICON, "rb") as f:
                return reply(f.read(), "image/png", keep="max-age=86400")
        if method == "GET" and path == "/page":
            version, _, part = ask.partition("-")
            if version != self.version or not 0 <= int(part) < self.parts:
                return refuse("the page has changed. Load it again", "404 Not Found")
            with open(self.page, "rb") as f:
                f.seek(int(part) * PART)
                return reply(f.read(PART), "application/octet-stream", keep="max-age=31536000, immutable")
        return refuse("there is nothing here", "404 Not Found")

    def command(self, line):
        """Like over USB, but not the ones that stop the Pico for a while or show its Wi-Fi password."""
        if line.split(" ")[0] not in COMMANDS:
            return "ERR unknown command"
        try:
            return self.run(line)
        except Exception as e:
            return "ERR %s" % e
