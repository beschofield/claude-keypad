#!/usr/bin/env python3
"""Talk to the keypad over USB serial. Standard library only.

    python3 host/keypad.py listen            show key presses (keeps the keypad awake)
    python3 host/keypad.py send "S 3 need"   send one or more commands
    python3 host/keypad.py states            put every state on a key, then listen

Port: set KEYPAD_PORT, otherwise it's found automatically (Mac or Linux).
"""

import glob
import os
import select
import sys
import termios
import time
import tty


def find_port():
    port = os.environ.get("KEYPAD_PORT")
    if port:
        return port
    # Mac: /dev/cu.usbmodem*. Linux: a stable by-id name if there is one,
    # else /dev/ttyACM* (your user needs to be in the `dialout` group).
    ports = (sorted(glob.glob("/dev/cu.usbmodem*"))
             or sorted(glob.glob("/dev/serial/by-id/*MicroPython*"))
             or sorted(glob.glob("/dev/ttyACM*")))
    if not ports:
        raise SystemExit("Keypad not found: is it plugged in?")
    return ports[0]


class Link:
    """A line-based connection to the keypad."""

    def __init__(self, port=None):
        self.port = port or find_port()
        self.fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        tty.setraw(self.fd)
        attrs = termios.tcgetattr(self.fd)
        attrs[2] |= termios.CLOCAL | termios.CREAD
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        self._buf = b""

    def send(self, line):
        os.write(self.fd, (line.strip() + "\n").encode())

    def read_lines(self, timeout):
        """Return the complete lines that arrive within `timeout` seconds."""
        out = []
        end = time.monotonic() + timeout
        while True:
            left = end - time.monotonic()
            if left <= 0:
                break
            ready, _, _ = select.select([self.fd], [], [], left)
            if not ready:
                break
            try:
                chunk = os.read(self.fd, 1024)
            except BlockingIOError:
                continue
            if not chunk:
                break
            self._buf += chunk
            while b"\n" in self._buf:
                raw, self._buf = self._buf.split(b"\n", 1)
                line = raw.decode(errors="replace").strip()
                if line:
                    out.append(line)
        return out

    def read_available(self):
        """Return whatever complete lines are waiting, without blocking.
        Raises OSError if the keypad has been unplugged."""
        try:
            chunk = os.read(self.fd, 4096)
        except BlockingIOError:
            return []
        if not chunk:
            raise OSError("keypad disconnected")
        self._buf += chunk
        out = []
        while b"\n" in self._buf:
            raw, self._buf = self._buf.split(b"\n", 1)
            line = raw.decode(errors="replace").strip()
            if line:
                out.append(line)
        return out

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass


def describe(line):
    """Add the pad label to key events, e.g. 'P 13' -> 'P 13  (key D)'."""
    parts = line.split()
    if len(parts) == 2 and parts[0] in ("P", "L") and parts[1].isdigit():
        kind = "press" if parts[0] == "P" else "long press"
        return "%s  (%s, key %X)" % (line, kind, int(parts[1]))
    return line


def listen(link, ping_every=3.0):
    print("Listening on %s (Ctrl-C to stop)" % link.port)
    link.send("HELLO")
    next_ping = 0
    while True:
        if time.monotonic() >= next_ping:
            link.send("PING")
            next_ping = time.monotonic() + ping_every
        for line in link.read_lines(0.2):
            if line != "PONG":
                print(describe(line), flush=True)


def main(argv):
    if len(argv) < 2 or argv[1] not in ("listen", "send", "states"):
        print(__doc__)
        return 2
    link = Link()
    try:
        if argv[1] == "send":
            for cmd in argv[2:]:
                link.send(cmd)
            for line in link.read_lines(0.5):
                print(describe(line))
        elif argv[1] == "states":
            names = ["idle", "work", "need", "done", "err"]
            link.send("S * off")
            for k in range(16):
                link.send("S %d %s" % (k, names[k % len(names)]))
            for line in link.read_lines(0.3):
                print(describe(line))
            listen(link)
        else:
            listen(link)
    except KeyboardInterrupt:
        pass
    finally:
        link.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
