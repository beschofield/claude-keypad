#!/usr/bin/env python3
"""Claude Code hook: tell the keypad bridge what a session just did.

Claude Code runs this for each hook event with a JSON description on stdin.
Rules, because this runs inside every Claude session:
  * print nothing (some hooks' output is shown to Claude),
  * always exit 0, whatever goes wrong,
  * never wait: one short message to 127.0.0.1, or nothing if no bridge
    is listening (the connection is refused at once).

Works the same on the Mac and on Linux. The bridge that has the keypad
listens on the port, directly or through an SSH tunnel from the Mac.
"""

import json
import os
import socket
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Events where it's worth finding the session's terminal and SSH connection
# on the Mac (one `ps`, in a forked child). Stop and Notification are there so
# a session the bridge only met mid-turn (after a bridge restart, or the
# keypad moving) can still be jumped to once the turn ends. On Linux it's a
# few /proc reads, well under a millisecond, so it's done on every event.
_FIND_TTY = ("SessionStart", "UserPromptSubmit", "Stop", "Notification")
# Events where a T3 Code session's thread is looked up (again, if not found
# yet). On Linux it's done on every event (about 5 ms), so a T3 thread the
# bridge only met mid-turn can be opened before its turn ends.
_FIND_T3 = ("SessionStart", "UserPromptSubmit", "Stop", "Notification")


def _is_claude(args):
    a = args.lower()
    first = os.path.basename(a.split(" ", 1)[0])
    return (first == "claude" or "/claude/versions/" in a
            or "/claude-code/" in a)


def _ancestors(start_pid, depth=12):
    """[(pid, tty, args)] from the hook's parent upwards (costs one `ps`)."""
    try:
        out = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,tty=,args="],
                             capture_output=True, text=True, timeout=1).stdout
    except Exception:
        return []
    procs = {}
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) == 4 and parts[0].isdigit() and parts[1].isdigit():
            procs[int(parts[0])] = (int(parts[1]), parts[2], parts[3])
    chain, pid = [], start_pid
    for _ in range(depth):
        if pid not in procs or pid <= 1:
            break
        ppid, tty, args = procs[pid]
        chain.append((pid, tty, args))
        pid = ppid
    return chain


def _proc_ancestors(start_pid, depth=12):
    """Linux: like _ancestors, but read straight from /proc. No `ps` and well
    under a millisecond, so it runs before the hook exits, while every
    process in the chain is still there."""
    chain, pid = [], start_pid
    for _ in range(depth):
        if pid <= 1:
            break
        try:
            with open("/proc/%d/stat" % pid, "rb") as f:
                stat = f.read().decode(errors="replace")
            with open("/proc/%d/cmdline" % pid, "rb") as f:
                args = f.read().replace(b"\0", b" ").decode(errors="replace").strip()
        except OSError:
            break
        fields = stat.rsplit(")", 1)[-1].split()   # after "pid (name)"
        ppid, tty_nr = int(fields[1]), int(fields[4])
        tty = "?"
        if tty_nr:
            for fd in (0, 1, 2):
                try:
                    dev = os.readlink("/proc/%d/fd/%d" % (pid, fd))
                except OSError:
                    continue
                if dev.startswith("/dev/pts/") or dev.startswith("/dev/tty"):
                    tty = dev[len("/dev/"):]
                    break
        chain.append((pid, tty, args or "?"))
        pid = ppid
    return chain


def _claude_process(chain):
    """The Claude Code process in `chain`: (pid, tty)."""
    tty_seen = None
    for pid, tty, args in chain:
        has_tty = tty not in ("??", "?", "-", "")
        if _is_claude(args):
            return pid, ("/dev/" + tty if has_tty else None)
        if has_tty and not tty_seen:
            tty_seen = "/dev/" + tty
    # Couldn't tell which process is Claude: keep the terminal, but no pid,
    # so the bridge never frees the key just because a helper process exited.
    return None, tty_seen


def _launched_by(chain):
    """Which app started this Claude, from the processes above it: "t3code"
    for T3 Code (its server runs Claude through the Agent SDK), else None."""
    above = False
    for _pid, _tty, args in chain:
        a = args.lower()
        if above and ("t3 code" in a or "/.t3/" in a or "t3code" in a):
            return "t3code"
        if _is_claude(args):
            above = True
    return None


def _ssh_from_ancestors(chain):
    """SSH_CONNECTION from the nearest parent process that has it (Linux only,
    via /proc). For when Claude Code doesn't pass it on to its hooks."""
    for pid, _tty, _args in chain:
        try:
            with open("/proc/%d/environ" % pid, "rb") as f:
                env = f.read().split(b"\0")
        except OSError:
            continue
        for item in env:
            if item.startswith(b"SSH_CONNECTION="):
                return item.split(b"=", 1)[1].decode(errors="replace") or None
    return None


def _debug(msg, chain, ssh_from):
    """With ~/.claude-keypad/debug present, note what the hook could find
    (program names only, not full command lines) in hook-debug.log."""
    home = os.path.expanduser("~/.claude-keypad")
    if not os.path.exists(os.path.join(home, "debug")):
        return
    names = ["%d:%s:%s" % (pid, tty, os.path.basename(args.split(" ", 1)[0]))
             for pid, tty, args in chain]
    line = {"t": time.strftime("%H:%M:%S"), "event": msg["event"],
            "ms": round((time.monotonic() - _T0) * 1000, 1),
            "session": (msg["session"] or "")[:8], "ssh": msg.get("ssh"),
            "ssh_from": ssh_from, "pid": msg.get("pid"), "tty": msg.get("tty"),
            "app": msg.get("app"), "t3": msg.get("t3"),
            "chain": names}
    with open(os.path.join(home, "hook-debug.log"), "a") as f:
        f.write(json.dumps(line) + "\n")


def _send(msg, port):
    s = socket.create_connection(("127.0.0.1", port), timeout=0.3)
    try:
        s.sendall(json.dumps(msg).encode() + b"\n")
    finally:
        s.close()


_T0 = time.monotonic()


def main():
    import bridge_config as cfg
    data = json.loads(sys.stdin.read() or "{}")
    event = data.get("hook_event_name") or (sys.argv[1] if len(sys.argv) > 1 else "")
    msg = {"event": event, "session": data.get("session_id"),
           "cwd": data.get("cwd"),
           "host": os.environ.get("KEYPAD_TEST_HOST") or socket.gethostname(),
           "ssh": os.environ.get("SSH_CONNECTION")}
    tool = data.get("tool_name") or ""
    if event == "PostToolUse" and tool.endswith(tuple(cfg.WAIT_TOOLS)):
        # Claude is about to wait on background work (see WAIT_TOOLS).
        tool_input = data.get("tool_input") or {}
        msg["waiting"] = tool_input.get("waiting") is not False
    linux = os.path.isdir("/proc/self")
    if event in _FIND_TTY or linux:
        claude_pid = os.getppid()
        if linux:
            chain = _proc_ancestors(claude_pid)      # Linux: fast, no ps
        else:
            # Mac: finding the terminal takes a `ps` call (~40 ms). Do it in a
            # child process and let this one exit at once, so Claude isn't
            # kept waiting.
            if os.fork():
                return                          # parent: done
            os.setsid()
            devnull = os.open(os.devnull, os.O_RDWR)
            for fd in (0, 1, 2):                # let go of Claude's pipes
                os.dup2(devnull, fd)
            chain = _ancestors(claude_pid)
        msg["pid"], msg["tty"] = _claude_process(chain)
        msg["app"] = _launched_by(chain)
        if msg["app"] == "t3code":
            # T3 may stop and restart Claude between turns; a gone pid
            # mustn't free the key. SessionEnd still does.
            msg["pid"] = None
            if event in _FIND_T3 or linux:
                try:                    # its thread, for the Mac to open
                    import t3code
                    msg["t3"] = t3code.thread_ref(msg["session"] or "")[0]
                except Exception:
                    pass
        ssh_from = "hook env" if msg["ssh"] else None
        if not msg["ssh"]:
            msg["ssh"] = _ssh_from_ancestors(chain)
            if msg["ssh"]:
                ssh_from = "parent process"
        try:
            _debug(msg, chain, ssh_from)
        except Exception:
            pass
    _send(msg, cfg.PORT)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
