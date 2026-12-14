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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Events where it's worth finding the session's terminal (costs one `ps`).
_FIND_TTY = ("SessionStart", "UserPromptSubmit")


def _is_claude(args):
    a = args.lower()
    first = os.path.basename(a.split(" ", 1)[0])
    return (first == "claude" or "/claude/versions/" in a
            or "/claude-code/" in a)


def _claude_process(start_pid):
    """Walk up from the hook's parent to the Claude Code process: (pid, tty)."""
    try:
        out = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,tty=,args="],
                             capture_output=True, text=True, timeout=1).stdout
    except Exception:
        return None, None
    procs = {}
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) == 4 and parts[0].isdigit() and parts[1].isdigit():
            procs[int(parts[0])] = (int(parts[1]), parts[2], parts[3])
    pid, tty_seen = start_pid, None
    for _ in range(6):
        if pid not in procs:
            break
        ppid, tty, args = procs[pid]
        has_tty = tty not in ("??", "?", "-", "")
        if _is_claude(args):
            return pid, ("/dev/" + tty if has_tty else None)
        if has_tty and not tty_seen:
            tty_seen = "/dev/" + tty
        pid = ppid
    # Couldn't tell which process is Claude: keep the terminal, but no pid,
    # so the bridge never frees the key just because a helper process exited.
    return None, tty_seen


def _send(msg, port):
    s = socket.create_connection(("127.0.0.1", port), timeout=0.3)
    try:
        s.sendall(json.dumps(msg).encode() + b"\n")
    finally:
        s.close()


def main():
    import bridge_config as cfg
    data = json.loads(sys.stdin.read() or "{}")
    event = data.get("hook_event_name") or (sys.argv[1] if len(sys.argv) > 1 else "")
    msg = {"event": event, "session": data.get("session_id"),
           "cwd": data.get("cwd"),
           "host": os.environ.get("KEYPAD_TEST_HOST") or socket.gethostname(),
           "ssh": os.environ.get("SSH_CONNECTION")}
    if event in _FIND_TTY:
        # Finding the terminal takes a `ps` call (~40 ms). Do it in a child
        # process and let this one exit at once, so Claude isn't kept waiting.
        claude_pid = os.getppid()
        if os.fork():
            return                          # parent: done
        os.setsid()
        devnull = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):                # let go of Claude's pipes
            os.dup2(devnull, fd)
        msg["pid"], msg["tty"] = _claude_process(claude_pid)
    _send(msg, cfg.PORT)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
