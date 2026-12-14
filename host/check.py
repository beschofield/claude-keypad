#!/usr/bin/env python3
"""Quick checks for a new machine. No Claude involved; run in a plain tab.

On the Mac (in a plain Ghostty tab):
    python3 host/check.py               can we see and focus Ghostty tabs?
    python3 host/check.py ssh "<SSH_CONNECTION from Linux>"
                                        can we find the Mac tab of an SSH session?
On Linux (in an SSH session from the Mac, or at the desktop):
    python3 host/check.py               python, ps, serial port, SSH details

Each prints a short report between two marker lines to paste back into the
planning session. Only terminal IDs (ttys) and process numbers are read:
no titles, no terminal contents.
"""

import grp
import glob
import os
import platform
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bridge_config as cfg   # noqa: E402

report = []


def note(key, value):
    report.append("%s: %s" % (key, value))
    print("  %-26s %s" % (key, value))


def cmd(args):
    try:
        return subprocess.run(args, capture_output=True, text=True,
                              timeout=5).stdout.strip()
    except Exception as e:
        return "error: %s" % e


def common():
    note("machine", "%s %s" % (platform.system(), platform.release()))
    note("python", "%s (%s)" % (platform.python_version(), sys.executable))
    note("claude code version", cmd(["claude", "--version"]) or "not found")
    note("inside claude session", "yes (use a plain tab!)"
         if os.environ.get("CLAUDECODE") else "no")
    try:
        my_tty = os.ttyname(sys.stdin.fileno())
    except OSError:
        my_tty = None
    note("this tab's tty", my_tty or "none")
    return my_tty


def port_open():
    try:
        socket.create_connection(("127.0.0.1", cfg.PORT), timeout=0.5).close()
        return "yes (a bridge or tunnel is listening)"
    except OSError:
        return "no"


def focus_test(ghostty, tty, cwd=None):
    print("\nFocus test: within 5 seconds, click a DIFFERENT Ghostty tab or another app.")
    for n in range(5, 0, -1):
        print("  %d..." % n, end="", flush=True)
        time.sleep(1)
    print()
    ok, what = ghostty.focus(tty, cwd)
    note("focus result", what)
    try:
        seen = input("Did the expected tab come to the front? [y/n] ").strip().lower()
    except EOFError:
        seen = "?"
    note("came to front", {"y": "yes", "n": "NO"}.get(seen[:1], seen or "?"))


def mac_ghostty():
    import ghostty
    note("ghostty version", cmd(["defaults", "read",
                                 "/Applications/Ghostty.app/Contents/Info.plist",
                                 "CFBundleShortVersionString"]) or "not found")
    my_tty = common()
    print("\nAsking Ghostty for its terminals (macOS may ask permission now)...")
    try:
        terms = ghostty.list_terminals()
    except RuntimeError as e:
        note("list terminals", "FAILED: %s" % e)
        return
    ttys = [t for t, _ in terms]
    note("ghostty terminals", len(terms))
    note("tty format from ghostty", ttys[0] if ttys else "n/a")
    found = my_tty in ttys or (my_tty and my_tty.replace("/dev/", "") in ttys)
    note("this tab found by tty", "yes" if found else "NO")
    if "--no-focus" not in sys.argv:
        focus_test(ghostty, my_tty, os.getcwd())


def mac_ssh(conn):
    import ghostty
    note("ssh connection", conn)
    tty, how = ghostty.tty_for_ssh(conn)
    note("mac tab tty", tty or "not found")
    note("how", how)
    if tty and "--no-focus" not in sys.argv:
        focus_test(ghostty, tty)


def linux():
    my_tty = common()
    note("hostname", socket.gethostname())
    conn = os.environ.get("SSH_CONNECTION")
    note("SSH_CONNECTION", conn or "none (not in an SSH session)")
    import hook
    pid, tty = hook._claude_process(os.getppid())
    note("hook sees tty", tty or "none")
    note("ps works", "yes" if cmd(["ps", "-o", "pid=", "-p", str(os.getpid())]) else "NO")
    note("port %d open" % cfg.PORT, port_open())
    ports = glob.glob("/dev/serial/by-id/*") + glob.glob("/dev/ttyACM*")
    note("keypad serial ports", ", ".join(ports) or "none (not plugged in here)")
    try:
        groups = [g.gr_name for g in grp.getgrall() if os.getlogin() in g.gr_mem]
    except OSError:
        groups = []
    note("in dialout group", "yes" if "dialout" in groups else "no (needed to use the keypad here)")
    note("ghostty version", (cmd(["ghostty", "+version"]).splitlines() or ["not found"])[0])
    if conn:
        print('\nOn the Mac, in a plain Ghostty tab, run:\n  python3 host/check.py ssh "%s"'
              % conn)


def finish():
    print("\n----- paste everything between these lines back into the planning session -----")
    print("\n".join(report))
    print("----- end -----")


def main():
    print("claude-keypad check\n")
    if sys.platform == "darwin":
        if len(sys.argv) > 2 and sys.argv[1] == "ssh":
            common()
            mac_ssh(sys.argv[2])
        else:
            mac_ghostty()
    else:
        linux()
    finish()
    return 0


if __name__ == "__main__":
    sys.exit(main())
