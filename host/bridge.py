#!/usr/bin/env python3
"""The keypad bridge: runs on the Mac, between Claude Code and the keypad.

  * Hooks (hook.py) send it events; it gives each Claude session a key
    and sets that key's state (see bridge_config.py).
  * It keeps the keypad connected: heartbeats, and replays every key after
    the keypad is unplugged or restarted.
  * Key presses come back here: a press brings that session's Ghostty tab
    to the front (see ghostty.py and JUMP in bridge_config.py).

    python3 host/bridge.py            run (Ctrl-C to stop)
    python3 host/bridge.py status     show which session is on which key
"""

import json
import os
import select
import signal
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bridge_config as cfg          # noqa: E402
import ghostty                       # noqa: E402
from keypad import Link              # noqa: E402

NUM_KEYS = 16


def log(*args):
    print(time.strftime("%H:%M:%S"), *args, flush=True)


class Session:
    def __init__(self, sid, key):
        self.id = sid
        self.key = key
        self.state = "idle"
        self.cwd = None
        self.tty = None
        self.pid = None

    @property
    def label(self):
        name = os.path.basename(self.cwd.rstrip("/")) if self.cwd else "?"
        return "%s (%s)" % (name, self.id[:8])

    def as_dict(self):
        return {"key": self.key, "key_label": "%X" % self.key, "state": self.state,
                "session": self.id, "cwd": self.cwd, "tty": self.tty, "pid": self.pid}


class Bridge:
    def __init__(self):
        self.sessions = {}                 # session id -> Session
        self.by_key = [None] * NUM_KEYS    # key -> Session
        self.link = None
        self._next_try = 0
        self._next_ping = 0
        self._next_alive = 0
        os.makedirs(cfg.HOME, mode=0o700, exist_ok=True)
        if os.path.exists(cfg.SOCKET):
            os.unlink(cfg.SOCKET)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.sock.bind(cfg.SOCKET)
        os.chmod(cfg.SOCKET, 0o600)

    # ---- keypad ------------------------------------------------------------
    def send(self, line):
        if self.link:
            try:
                self.link.send(line)
            except OSError:
                self._lost()

    def push(self, key):
        s = self.by_key[key]
        self.send("S %d %s" % (key, s.state if s else "off"))

    def push_all(self):
        self.send("S * off")
        for s in self.sessions.values():
            self.push(s.key)

    def _connect(self):
        try:
            self.link = Link()
        except (OSError, SystemExit):
            self.link = None
            return
        log("keypad connected on", self.link.port)
        self.send("HELLO")
        self.push_all()

    def _lost(self):
        if self.link:
            log("keypad disconnected")
            self.link.close()
        self.link = None

    def on_keypad_line(self, line):
        parts = line.split()
        if parts[0] == "HELLO":
            self.push_all()                 # keypad restarted: replay everything
        elif parts[0] in ("P", "L") and len(parts) == 2 and parts[1].isdigit():
            self.on_key(parts[0], int(parts[1]))
        elif parts[0] == "ERR":
            log("keypad error:", line)

    def on_key(self, kind, key):
        s = self.by_key[key] if 0 <= key < NUM_KEYS else None
        if not s:
            log("key %X pressed: no session" % key)
            return
        if kind == "P":
            self.jump(key, s)
            new = cfg.ACK_STATES.get(s.state)
        else:
            log("key %X long press -> dismiss %s" % (key, s.label))
            new = cfg.LONG_PRESS_STATES.get(s.state)
        if new and new != s.state:
            s.state = new
            self.push(key)
            self.save_status()

    def jump(self, key, s):
        if cfg.JUMP != "ghostty":
            log("key %X pressed: %s" % (key, s.label))
            return
        if not s.tty:
            log("key %X pressed: %s isn't running in a terminal, nothing to bring up"
                % (key, s.label))
            return

        def work():   # osascript can take a moment; keep the main loop free
            ok, what = ghostty.focus(s.tty, s.cwd)
            log("key %X -> %s: %s" % (key, s.label, what))
        threading.Thread(target=work, daemon=True).start()

    # ---- sessions ----------------------------------------------------------
    def on_event(self, msg):
        sid, event = msg.get("session"), msg.get("event")
        if not sid or event not in cfg.EVENT_STATES:
            return
        state = cfg.EVENT_STATES[event]
        s = self.sessions.get(sid)
        if state is None:                   # session over
            if s:
                self.free(s, "ended")
            return
        if not s:
            s = self.add(sid)
            if not s:
                return
        s.cwd = msg.get("cwd") or s.cwd
        s.tty = msg.get("tty") or s.tty
        s.pid = msg.get("pid") or s.pid
        if s.state != state:
            log("key %X %s: %s -> %s (%s)" % (s.key, s.label, s.state, state, event))
            s.state = state
            self.push(s.key)
        self.save_status()

    def add(self, sid):
        for key in cfg.KEY_ORDER:
            if self.by_key[key] is None:
                s = Session(sid, key)
                self.sessions[sid] = s
                self.by_key[key] = s
                return s
        log("all keys in use: session %s not shown" % sid[:8])
        return None

    def free(self, s, why):
        log("key %X %s: %s, key freed" % (s.key, s.label, why))
        del self.sessions[s.id]
        self.by_key[s.key] = None
        self.push(s.key)
        self.save_status()

    def check_alive(self):
        for s in list(self.sessions.values()):
            if s.pid:
                try:
                    os.kill(s.pid, 0)
                except ProcessLookupError:
                    self.free(s, "Claude process gone")
                except PermissionError:
                    pass

    def save_status(self):
        data = {"updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                "keypad": self.link.port if self.link else None,
                "keys": [s.as_dict() for s in sorted(self.sessions.values(),
                                                     key=lambda s: s.key)]}
        tmp = cfg.STATUS + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, cfg.STATUS)

    # ---- main loop ---------------------------------------------------------
    def run(self):
        log("bridge listening on", cfg.SOCKET)
        self.save_status()
        while True:
            now = time.monotonic()
            if not self.link and now >= self._next_try:
                self._connect()
                self._next_try = now + cfg.RECONNECT_EVERY
                if self.link:
                    self.save_status()
            if self.link and now >= self._next_ping:
                self.send("PING")
                self._next_ping = now + cfg.PING_EVERY
            if now >= self._next_alive:
                self.check_alive()
                self._next_alive = now + cfg.ALIVE_EVERY

            fds = [self.sock] + ([self.link.fd] if self.link else [])
            ready, _, _ = select.select(fds, [], [], 0.5)
            if self.sock in ready:
                data = self.sock.recv(65536)
                try:
                    self.on_event(json.loads(data))
                except ValueError:
                    pass
            if self.link and self.link.fd in ready:
                try:
                    lines = self.link.read_available()
                except OSError:
                    self._lost()
                    lines = []
                for line in lines:
                    if line != "PONG":
                        self.on_keypad_line(line)

    def close(self):
        if self.link:
            self.send("S * off")
            self.link.close()
        self.sock.close()
        if os.path.exists(cfg.SOCKET):
            os.unlink(cfg.SOCKET)


def show_status():
    try:
        with open(cfg.STATUS) as f:
            data = json.load(f)
    except FileNotFoundError:
        print("No status yet: is the bridge running?")
        return
    print("updated %s, keypad: %s" % (data["updated"], data["keypad"] or "not connected"))
    if not data["keys"]:
        print("no sessions")
    for k in data["keys"]:
        print("  key %s  %-5s %s  %s" % (k["key_label"], k["state"],
                                         k["cwd"] or "?", k["tty"] or ""))


def main(argv):
    if len(argv) > 1 and argv[1] == "status":
        show_status()
        return 0
    b = Bridge()
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    try:
        b.run()
    except KeyboardInterrupt:
        pass
    finally:
        b.close()
        log("bridge stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
