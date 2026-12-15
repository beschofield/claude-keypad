#!/usr/bin/env python3
"""The keypad bridge: runs on whichever machine the keypad is plugged into
(the Mac or the Linux desktop), between Claude Code and the keypad.

  * While it has the keypad, it listens on 127.0.0.1:PORT for hook events and
    gives each Claude session a key (see bridge_config.py). On the Mac it also
    keeps SSH tunnels open (TUNNELS) so Linux sessions' hooks arrive here.
  * It keeps the keypad connected: heartbeats, and replays every key after the
    keypad restarts. Unplug it and the bridge lets go of the port and tunnels,
    so the other machine's bridge can take over.
  * Key presses come back here. On the Mac a press brings that session's
    Ghostty tab to the front, including tabs SSH'd into Linux, or opens its
    thread in T3 Code for sessions T3 Code started.

    python3 host/bridge.py                run (Ctrl-C to stop)
    python3 host/bridge.py --no-tunnels   run, but never open SSH tunnels
    python3 host/bridge.py status         show which session is on which key
"""

import json
import os
import select
import signal
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bridge_config as cfg          # noqa: E402
import ghostty                       # noqa: E402
import t3code                        # noqa: E402
from keypad import Link              # noqa: E402

NUM_KEYS = 16
IS_MAC = sys.platform == "darwin"
HOSTNAME = socket.gethostname()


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
        self.host = None
        self.ssh = None
        self.app = None          # "t3code" if T3 Code started this Claude
        self.t3 = None           # its T3 thread, "<env>/<thread>", from the hook
        self.waiting = False     # this turn asked to wait on background work
        self.last_event = time.monotonic()
        self.dark = False        # quiet too long or its tab closed: light off
        self.ssh_seen = False    # its SSH connection has been found on this Mac

    @property
    def local(self):
        return not self.host or self.host == HOSTNAME

    @property
    def label(self):
        name = os.path.basename(self.cwd.rstrip("/")) if self.cwd else "?"
        where = "" if self.local else " on %s" % self.host
        app = " in T3 Code" if self.app == "t3code" else ""
        return "%s%s%s (%s)" % (name, app, where, self.id[:8])

    def as_dict(self):
        return {"key": self.key, "key_label": "%X" % self.key, "state": self.state,
                "dark": self.dark,
                "session": self.id, "host": self.host, "cwd": self.cwd,
                "tty": self.tty, "pid": self.pid, "ssh": self.ssh, "app": self.app,
                "t3": self.t3, "waiting": self.waiting}


class Tunnel:
    """One background `ssh -N -R` so a remote machine's hooks reach us."""

    def __init__(self, host):
        self.host = host
        self.proc = None
        self.next_try = 0
        self.gave_up = False

    def cmd(self):
        fwd = "127.0.0.1:%d:127.0.0.1:%d" % (cfg.PORT, cfg.PORT)
        key = []
        if cfg.TUNNEL_KEY:
            key = ["-i", os.path.expanduser(cfg.TUNNEL_KEY), "-o", "IdentitiesOnly=yes"]
        return ["ssh", "-N", "-T", "-R", fwd, *key,
                "-o", "ExitOnForwardFailure=yes", "-o", "BatchMode=yes",
                "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
                "-o", "ControlMaster=no", "-o", "ControlPath=none", self.host]

    def tick(self, now):
        """Keep the tunnel up. Returns True if it started or dropped."""
        if self.gave_up:
            return False
        was_up = self.proc is not None
        self._tick(now)
        return was_up != (self.proc is not None)

    def _tick(self, now):
        if self.proc and self.proc.poll() is not None:
            err = (self.proc.stderr.read() or b"").decode(errors="replace").strip()
            last = err.splitlines()[-1] if err else ""
            log("tunnel to %s dropped%s" % (self.host, ": " + last if last else ""))
            self.proc = None
            if "Permission denied" in err or "Host key verification failed" in err:
                # Retrying can't fix this, and repeated failed logins can get
                # this Mac blocked by the server. Stop until the bridge restarts.
                log("tunnel to %s: login refused, not retrying. Set up the tunnel key "
                    "(host/README.md), then restart the bridge." % self.host)
                self.gave_up = True
                return
            self.next_try = now + cfg.TUNNEL_RETRY
        if not self.proc and now >= self.next_try:
            self.proc = subprocess.Popen(self.cmd(), stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            log("tunnel to %s started" % self.host)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            log("tunnel to %s closed" % self.host)
        self.proc = None
        self.next_try = 0
        self.gave_up = False     # replugging the keypad gives it one more try


class Bridge:
    def __init__(self, tunnels=True):
        self.sessions = {}                 # session id -> Session
        self.by_key = [None] * NUM_KEYS    # key -> Session
        self.link = None
        self.listener = None
        self.tunnels = [Tunnel(h) for h in cfg.TUNNELS] if IS_MAC and tunnels else []
        if IS_MAC and cfg.TUNNELS and not tunnels:
            log("--no-tunnels: not opening SSH tunnels to %d host(s)" % len(cfg.TUNNELS))
        self._next_try = 0
        self._next_ping = 0
        self._next_alive = 0
        self._next_tabs = 0
        self._tab_results = None           # list while a tab check runs
        os.makedirs(cfg.HOME, mode=0o700, exist_ok=True)

    # ---- keypad ------------------------------------------------------------
    def send(self, line):
        if self.link:
            try:
                self.link.send(line)
            except OSError:
                self._lost()

    def push(self, key):
        s = self.by_key[key]
        self.send("S %d %s" % (key, s.state if s and not s.dark else "off"))

    def push_all(self):
        self.send("S * off")
        for s in self.sessions.values():
            self.push(s.key)

    def _connect(self):
        try:
            link = Link()
        except (OSError, SystemExit):
            self.link = None
            return
        # Make sure it really is the keypad before using it: a running
        # service shouldn't send commands to some other USB serial device.
        try:
            link.send("HELLO")
            ok = any(l.startswith("HELLO claude-keypad") for l in link.read_lines(1.5))
        except OSError:
            ok = False
        if not ok:
            if getattr(self, "_not_keypad", None) != link.port:
                log("%s didn't answer as the keypad; ignoring it" % link.port)
                self._not_keypad = link.port
            link.close()
            self.link = None
            return
        self._not_keypad = None
        self.link = link
        log("keypad connected on", self.link.port)
        self.send("HELLO")
        self.push_all()
        self._listen()

    def _lost(self):
        if self.link:
            log("keypad disconnected: releasing port and tunnels, clearing sessions")
            self.link.close()
        self.link = None
        self._unlisten()
        for t in self.tunnels:
            t.stop()
        self.sessions.clear()
        self.by_key = [None] * NUM_KEYS
        self.save_status()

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
        changed = False
        self.jump(key, s)                   # every press brings the session up
        if kind == "P":
            new = cfg.ACK_STATES.get(s.state)
        else:
            log("key %X long press -> also dismiss %s" % (key, s.label))
            new = cfg.LONG_PRESS_STATES.get(s.state)
            s.waiting = False
        if s.dark:                          # picking it back up: light it again
            s.dark, s.last_event, changed = False, time.monotonic(), True
        if new and new != s.state:
            s.state, changed = new, True
        if changed:
            self.push(key)
            self.save_status()

    def jump(self, key, s):
        if not cfg.JUMP:
            log("key %X pressed: %s" % (key, s.label))
            return
        if s.app == "t3code":
            self.jump_t3(key, s)
            return
        if cfg.JUMP != "ghostty":
            log("key %X pressed: %s" % (key, s.label))
            return
        if not IS_MAC:
            log("key %X pressed: %s (Ghostty on Linux can't bring a tab forward yet)"
                % (key, s.label))
            return
        if s.local and not s.tty:
            log("key %X pressed: %s isn't running in a terminal (e.g. the desktop "
                "app), nothing to bring up" % (key, s.label))
            return

        def work():   # lsof / osascript can take a moment; keep the main loop free
            if s.local:
                tty, how = s.tty, "local terminal"
            else:
                tty, how = ghostty.tty_for_ssh(s.ssh)
            if not tty:
                log("key %X -> %s: no Ghostty tab found (%s)" % (key, s.label, how))
                return
            ok, what = ghostty.focus(tty, s.cwd if s.local else None)
            log("key %X -> %s: %s (%s, %s)" % (key, s.label, what, how, tty))
        threading.Thread(target=work, daemon=True).start()

    def jump_t3(self, key, s):
        if not IS_MAC:
            log("key %X pressed: %s (T3 Code threads can only be opened on the Mac)"
                % (key, s.label))
            return
        if not s.local and not s.t3:
            log("key %X pressed: %s (its hook found no T3 thread on %s yet)"
                % (key, s.label, s.host))
            return

        def work():
            ok, what = t3code.open_thread(s.id, s.t3)
            log("key %X -> %s: %s" % (key, s.label, what))
        threading.Thread(target=work, daemon=True).start()

    # ---- hook events -------------------------------------------------------
    def _listen(self):
        if self.listener:
            return
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("127.0.0.1", cfg.PORT))
            srv.listen(32)
            srv.setblocking(False)
        except OSError as e:
            log("can't listen on port %d: %s (retrying)" % (cfg.PORT, e))
            return
        self.listener = srv
        log("listening for hooks on 127.0.0.1:%d" % cfg.PORT)

    def _unlisten(self):
        if self.listener:
            self.listener.close()
            self.listener = None
            log("stopped listening for hooks")

    def _accept(self):
        try:
            conn, _ = self.listener.accept()
        except (BlockingIOError, OSError):
            return
        conn.settimeout(0.5)
        data = b""
        try:
            while len(data) < 65536:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
        except OSError:
            pass
        finally:
            conn.close()
        for line in data.splitlines():
            try:
                self.on_event(json.loads(line))
            except ValueError:
                pass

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
        # A session in the same Claude process or the same terminal as an
        # older one means the older one is over, even if its SessionEnd never
        # came (SSH dropped, /resume, a new id after picking it back up).
        old = self.replaced_by(sid, msg)
        if not s:
            prefer = old[0][0].key if old else None
            for o, why in old:
                self.free(o, "replaced by %s (%s)" % (sid[:8], why))
            s = self.add(sid, prefer)
            if not s:
                return
        else:
            for o, why in old:
                self.free(o, "replaced by %s (%s)" % (sid[:8], why))
        for field in ("cwd", "tty", "pid", "host", "ssh", "app", "t3"):
            if msg.get(field):
                if field == "ssh" and msg[field] != s.ssh:
                    s.ssh_seen = False
                setattr(s, field, msg[field])
        # Waiting on background work: a new turn (any event while the session
        # isn't mid-turn) forgets an old wait; the wait tool sets one; and a
        # turn that ends while waiting shows WAIT_STATE instead of "done".
        if event != "Stop" and s.state not in ("work", "need"):
            s.waiting = False
        if "waiting" in msg:
            s.waiting = bool(msg["waiting"])
        if state == "done" and s.waiting:
            state = cfg.WAIT_STATE
        s.last_event = time.monotonic()
        if s.state != state or s.dark:
            log("key %X %s: %s%s -> %s (%s)" % (s.key, s.label, s.state,
                                                " (dark)" if s.dark else "", state, event))
            s.state, s.dark = state, False
            self.push(s.key)
        self.save_status()

    def replaced_by(self, sid, msg):
        """Other sessions that the session `sid` replaces: [(session, why)].
        Same machine and either the same Claude pid (one Claude runs one
        session at a time) or the same terminal. Only events that carry a
        pid or tty can match (see _FIND_TTY in hook.py)."""
        pid, tty = msg.get("pid"), msg.get("tty")
        if not pid and not tty:
            return []
        host = msg.get("host") or HOSTNAME
        found = []
        for o in self.sessions.values():
            if o.id == sid or (o.host or HOSTNAME) != host:
                continue
            if pid and o.pid == pid:
                found.append((o, "same Claude process"))
            elif tty and o.tty == tty:
                found.append((o, "same terminal %s" % tty))
        return found

    def add(self, sid, prefer=None):
        keys = list(cfg.KEY_ORDER)
        if prefer is not None:
            keys.insert(0, prefer)           # the key of the session it replaces
        # The first key in order that's free or dark: a dark session gives up
        # its key (it gets a new one if it ever comes back), so keys stay
        # packed at the top-left.
        for key in keys:
            old = self.by_key[key]
            if old is not None and old.dark:
                self.free(old, "dark, key given to %s" % sid[:8])
                old = None
            if old is None:
                return self._place(sid, key)
        log("all keys in use: session %s not shown" % sid[:8])
        return None

    def _place(self, sid, key):
        s = Session(sid, key)
        self.sessions[sid] = s
        self.by_key[key] = s
        return s

    def free(self, s, why):
        log("key %X %s: %s, key freed" % (s.key, s.label, why))
        del self.sessions[s.id]
        self.by_key[s.key] = None
        self.push(s.key)
        self.save_status()

    def check_alive(self):
        # Only sessions on this machine: a remote pid means nothing here.
        for s in list(self.sessions.values()):
            if s.local and s.pid:
                try:
                    os.kill(s.pid, 0)
                except ProcessLookupError:
                    self.free(s, "Claude process gone")
                except PermissionError:
                    pass

    def check_quiet(self, now):
        """Turn off keys that have sat in a quiet state too long."""
        if not cfg.LIGHTS_OFF_AFTER:
            return
        for s in list(self.sessions.values()):
            if not s.dark and s.state in cfg.LIGHTS_OFF_STATES and \
                    now - s.last_event >= cfg.LIGHTS_OFF_AFTER:
                self.go_dark(s, "quiet for %d min" % ((now - s.last_event) // 60))

    def check_tabs(self):
        """Mac: turn off quiet Linux sessions whose SSH tab has been closed.
        lsof can take a moment, so it runs in a thread; the main loop picks
        up the answers in finish_tab_check()."""
        if not IS_MAC or self._tab_results is not None:
            return
        todo = [(s, s.ssh) for s in self.sessions.values()
                if not s.local and s.ssh and not s.dark]
        if not todo:
            return
        results = []
        self._tab_results = results

        def work():
            try:
                for s, ssh in todo:
                    results.append((s, ssh, ghostty.ssh_open(ssh)))
            finally:
                results.append(None)          # marks the check as finished
        threading.Thread(target=work, daemon=True).start()

    def finish_tab_check(self):
        results = self._tab_results
        if not results or results[-1] is not None:
            return                            # none running, or not done yet
        self._tab_results = None
        for s, ssh, is_open in results[:-1]:
            if self.sessions.get(s.id) is not s or s.ssh != ssh:
                continue                      # freed or reconnected meanwhile
            if is_open:
                s.ssh_seen = True
            elif is_open is False and s.ssh_seen and not s.dark and \
                    s.state in cfg.TAB_CLOSED_STATES:
                self.go_dark(s, "its SSH tab was closed")

    def go_dark(self, s, why):
        log("key %X %s: %s, light off (%s)" % (s.key, s.label, s.state, why))
        s.dark = True
        self.push(s.key)
        self.save_status()

    def save_status(self):
        data = {"updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                "machine": HOSTNAME,
                "keypad": self.link.port if self.link else None,
                "listening": bool(self.listener),
                "tunnels": {t.host: bool(t.proc and t.proc.poll() is None)
                            for t in self.tunnels},
                "keys": [s.as_dict() for s in sorted(self.sessions.values(),
                                                     key=lambda s: s.key)]}
        tmp = cfg.STATUS + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, cfg.STATUS)

    # ---- main loop ---------------------------------------------------------
    def run(self):
        log("bridge started on %s; waiting for the keypad" % HOSTNAME)
        self.save_status()
        while True:
            now = time.monotonic()
            if not self.link and now >= self._next_try:
                self._connect()
                self._next_try = now + cfg.RECONNECT_EVERY
                if self.link:
                    self.save_status()
            if self.link:
                if not self.listener:
                    self._listen()
                if any([t.tick(now) for t in self.tunnels]):
                    self.save_status()
                if now >= self._next_ping:
                    self.send("PING")
                    self._next_ping = now + cfg.PING_EVERY
            if now >= self._next_alive:
                self.check_alive()
                self.check_quiet(now)
                self._next_alive = now + cfg.ALIVE_EVERY
            self.finish_tab_check()
            if self.link and now >= self._next_tabs:
                self.check_tabs()
                self._next_tabs = now + cfg.TAB_CHECK_EVERY

            fds = ([self.listener] if self.listener else []) + \
                  ([self.link.fd] if self.link else [])
            ready, _, _ = select.select(fds, [], [], 0.5)
            if self.listener and self.listener in ready:
                self._accept()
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
        self._unlisten()
        for t in self.tunnels:
            t.stop()


def show_status():
    try:
        with open(cfg.STATUS) as f:
            data = json.load(f)
    except FileNotFoundError:
        print("No status yet: is the bridge running?")
        return
    print("updated %s on %s, keypad: %s, listening: %s" % (
        data["updated"], data.get("machine", "?"), data["keypad"] or "not connected",
        "yes" if data.get("listening") else "no"))
    for host, up in (data.get("tunnels") or {}).items():
        print("  tunnel to %s: %s" % (host, "up" if up else "down"))
    if not data["keys"]:
        print("  no sessions")
    for k in data["keys"]:
        where = "" if not k.get("host") or k["host"] == data.get("machine") \
            else " [%s]" % k["host"]
        state = k["state"] + (" (off)" if k.get("dark") else "")
        print("  key %s  %-11s %s%s  %s" % (k["key_label"], state,
                                           k["cwd"] or "?", where,
                                           "T3 Code" if k.get("app") == "t3code"
                                           else k["tty"] or ""))


def main(argv):
    if len(argv) > 1 and argv[1] == "status":
        show_status()
        return 0
    b = Bridge(tunnels="--no-tunnels" not in argv)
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
