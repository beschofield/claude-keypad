#!/usr/bin/env python3
"""Quick check of the Ghostty side, for the work Mac. No Claude involved.

Run it in an ordinary Ghostty tab (not inside a Claude session):

    python3 host/check.py

It reads only each Ghostty terminal's tty and process id (no titles, no
contents), brings this tab back to the front once, and prints a short report
to paste back into the planning session. macOS will ask once whether to let
it control Ghostty.
"""

import os
import platform
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ghostty   # noqa: E402

report = []


def note(key, value):
    report.append("%s: %s" % (key, value))
    print("  %-22s %s" % (key, value))


def cmd(args):
    try:
        return subprocess.run(args, capture_output=True, text=True,
                              timeout=5).stdout.strip()
    except Exception as e:
        return "error: %s" % e


def main():
    print("claude-keypad Ghostty check\n")

    note("macOS", platform.mac_ver()[0])
    note("python", "%s (%s)" % (platform.python_version(), sys.executable))
    note("ghostty version", cmd(["defaults", "read",
                                 "/Applications/Ghostty.app/Contents/Info.plist",
                                 "CFBundleShortVersionString"]) or "not found")
    note("claude code version", cmd(["claude", "--version"]) or "not found")
    note("inside claude session", "yes (run this in a plain tab!)"
         if os.environ.get("CLAUDECODE") else "no")

    try:
        my_tty = os.ttyname(sys.stdin.fileno())
    except OSError:
        my_tty = None
    ps_tty = cmd(["ps", "-o", "tty=", "-p", str(os.getpid())])
    note("this tab's tty", my_tty or "none")
    note("tty as ps shows it", ps_tty)     # what the hook records ("/dev/" + this)

    print("\nAsking Ghostty for its terminals (macOS may ask permission now)...")
    try:
        terms = ghostty.list_terminals()
    except RuntimeError as e:
        note("list terminals", "FAILED: %s" % e)
        return finish()
    note("ghostty terminals", len(terms))
    ttys = [t for t, _ in terms]
    note("tty format from ghostty", ttys[0] if ttys else "n/a")
    match = my_tty in ttys or (my_tty and my_tty.replace("/dev/", "") in ttys)
    note("this tab found by tty", "yes" if match else "NO")

    if "--no-focus" in sys.argv:
        return finish()
    print("\nFocus test: within 5 seconds, click a DIFFERENT Ghostty tab or another app.")
    for n in range(5, 0, -1):
        print("  %d..." % n, end="", flush=True)
        time.sleep(1)
    print()
    ok, what = ghostty.focus(my_tty, os.getcwd())
    note("focus result", what)
    try:
        seen = input("Did this tab come back to the front? [y/n] ").strip().lower()
    except EOFError:
        seen = "?"
    note("came back to front", {"y": "yes", "n": "NO"}.get(seen[:1], seen or "?"))
    return finish()


def finish():
    print("\n----- paste everything between these lines back into the planning session -----")
    print("\n".join(report))
    print("----- end -----")
    return 0


if __name__ == "__main__":
    sys.exit(main())
