#!/usr/bin/env python3
"""Claude Code hook: tell the keypad bridge what a session just did.

Claude Code runs this for each hook event with a JSON description on stdin.
Rules, because this runs inside every Claude session:
  * print nothing (some hooks' output is shown to Claude),
  * always exit 0, whatever goes wrong,
  * never wait: one datagram to the bridge, or nothing if it isn't running.
"""

import json
import os
import socket
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Events where it's worth finding the session's terminal (costs one `ps`).
_FIND_TTY = ("SessionStart", "UserPromptSubmit")


def _claude_process(start_pid):
    """Walk up from the hook's parent to the Claude Code process: (pid, tty)."""
    try:
        out = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,tty=,comm="],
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
        ppid, tty, comm = procs[pid]
        has_tty = tty not in ("??", "-", "")
        if _is_claude(comm):
            return pid, ("/dev/" + tty if has_tty else None)
        if has_tty and not tty_seen:
            tty_seen = "/dev/" + tty
        pid = ppid
    # Couldn't tell which process is Claude: keep the terminal, but no pid,
    # so the bridge never frees the key just because a helper process exited.
    return None, tty_seen


def _is_claude(comm):
    c = comm.lower()
    return (os.path.basename(c) == "claude" or "/claude/versions/" in c
            or "/claude-code/" in c)


def main():
    import bridge_config as cfg
    if not os.path.exists(cfg.SOCKET):
        return                      # bridge not running: nothing to do
    data = json.loads(sys.stdin.read() or "{}")
    event = data.get("hook_event_name") or (sys.argv[1] if len(sys.argv) > 1 else "")
    msg = {"event": event, "session": data.get("session_id"),
           "cwd": data.get("cwd")}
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
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(json.dumps(msg).encode(), cfg.SOCKET)
    finally:
        s.close()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
