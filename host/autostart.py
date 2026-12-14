#!/usr/bin/env python3
"""Start the keypad bridge automatically at login (Mac or Linux).

    python3 host/autostart.py install --dry-run   show what would be set up
    python3 host/autostart.py install             set up and start it now
    python3 host/autostart.py status              is it running?
    python3 host/autostart.py log                 last lines of its log
    python3 host/autostart.py uninstall           stop it and remove it

Mac: a LaunchAgent (~/Library/LaunchAgents/claude-keypad.bridge.plist),
     log in ~/.claude-keypad/bridge.log. It opens the SSH tunnels listed in
     ~/.claude-keypad/config.json, like running the bridge by hand.
Linux: a systemd user service (claude-keypad-bridge), log via journalctl.

The service restarts the bridge if it ever stops. The bridge itself waits
quietly until the keypad is plugged in, so it's fine to have it on both
machines.
"""

import os
import plistlib
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BRIDGE = os.path.join(HERE, "bridge.py")
LABEL = "claude-keypad.bridge"
HOME_DIR = os.path.expanduser("~/.claude-keypad")
MAC_PLIST = os.path.expanduser("~/Library/LaunchAgents/%s.plist" % LABEL)
MAC_LOG = os.path.join(HOME_DIR, "bridge.log")
LINUX_UNIT_NAME = "claude-keypad-bridge.service"
LINUX_UNIT = os.path.expanduser("~/.config/systemd/user/" + LINUX_UNIT_NAME)
IS_MAC = sys.platform == "darwin"


def python():
    return shutil.which("python3") or sys.executable


def run(args, check=False):
    p = subprocess.run(args, capture_output=True, text=True)
    if check and p.returncode != 0:
        sys.exit("%s failed: %s" % (" ".join(args), (p.stderr or p.stdout).strip()))
    return p


def other_bridges():
    """Bridges already running by hand (they'd fight over the keypad)."""
    out = run(["ps", "-A", "-o", "pid=,args="]).stdout
    mine = []
    for line in out.splitlines():
        pid, _, args = line.strip().partition(" ")
        if BRIDGE in args or args.endswith("host/bridge.py") or "host/bridge.py " in args:
            if "autostart.py" not in args and int(pid) != os.getpid():
                mine.append(pid)
    return mine


# ---- Mac ---------------------------------------------------------------------
def mac_plist():
    return {
        "Label": LABEL,
        "ProgramArguments": [python(), "-u", BRIDGE],
        "WorkingDirectory": os.path.dirname(HERE),
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 10,
        "StandardOutPath": MAC_LOG,
        "StandardErrorPath": MAC_LOG,
        "EnvironmentVariables": {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin"},
    }


def mac_target():
    return "gui/%d" % os.getuid()


def mac_loaded():
    return run(["launchctl", "print", "%s/%s" % (mac_target(), LABEL)]).returncode == 0


def mac_install(dry):
    data = plistlib.dumps(mac_plist()).decode()
    print("LaunchAgent: %s\n%s" % (MAC_PLIST, data))
    print("Log: %s" % MAC_LOG)
    if dry:
        print("Dry run: nothing changed.")
        return
    os.makedirs(os.path.dirname(MAC_PLIST), exist_ok=True)
    os.makedirs(HOME_DIR, mode=0o700, exist_ok=True)
    if mac_loaded():
        print("Stopping the running bridge first...")
        mac_stop()
    with open(MAC_PLIST, "w") as f:
        f.write(data)
    # macOS sometimes refuses a bootstrap right after a bootout ("5:
    # Input/output error") while it's still tearing the old one down. Retry.
    for attempt in range(5):
        p = run(["launchctl", "bootstrap", mac_target(), MAC_PLIST])
        if p.returncode == 0 or mac_loaded():
            print("Installed and started. It starts again at every login.")
            return
        time.sleep(1)
    sys.exit("launchctl bootstrap failed: %s\nTry: launchctl bootstrap %s %s"
             % ((p.stderr or p.stdout).strip(), mac_target(), MAC_PLIST))


def mac_stop():
    """Stop the service and wait until macOS has really unloaded it."""
    run(["launchctl", "bootout", "%s/%s" % (mac_target(), LABEL)])
    for _ in range(20):
        if not mac_loaded():
            return
        time.sleep(0.25)


def mac_uninstall():
    if mac_loaded():
        mac_stop()
        print("Stopped.")
    if os.path.exists(MAC_PLIST):
        os.remove(MAC_PLIST)
        print("Removed %s" % MAC_PLIST)
    print("Log left at %s (delete it if you like)." % MAC_LOG)


def mac_status():
    p = run(["launchctl", "print", "%s/%s" % (mac_target(), LABEL)])
    if p.returncode != 0:
        print("Not installed (or not loaded).")
        return
    for line in p.stdout.splitlines():
        line = line.strip()
        if line.startswith(("state =", "pid =", "last exit code =")):
            print(" ", line)


# ---- Linux -------------------------------------------------------------------
def linux_unit():
    return ("[Unit]\nDescription=claude-keypad bridge\n\n"
            "[Service]\nExecStart=%s -u %s\nRestart=always\nRestartSec=5\n\n"
            "[Install]\nWantedBy=default.target\n" % (python(), BRIDGE))


def linux_install(dry):
    print("systemd user service: %s\n%s" % (LINUX_UNIT, linux_unit()))
    print("Log: journalctl --user -u %s" % LINUX_UNIT_NAME)
    if dry:
        print("Dry run: nothing changed.")
        return
    os.makedirs(os.path.dirname(LINUX_UNIT), exist_ok=True)
    with open(LINUX_UNIT, "w") as f:
        f.write(linux_unit())
    run(["systemctl", "--user", "daemon-reload"], check=True)
    run(["systemctl", "--user", "enable", "--now", LINUX_UNIT_NAME], check=True)
    print("Installed and started. It starts whenever you log in.")


def linux_uninstall():
    run(["systemctl", "--user", "disable", "--now", LINUX_UNIT_NAME])
    if os.path.exists(LINUX_UNIT):
        os.remove(LINUX_UNIT)
        print("Removed %s" % LINUX_UNIT)
    run(["systemctl", "--user", "daemon-reload"])
    print("Stopped and removed.")


def linux_status():
    print(run(["systemctl", "--user", "status", "--no-pager", "--lines=0",
               LINUX_UNIT_NAME]).stdout.strip() or "Not installed.")


# ---- main --------------------------------------------------------------------
def main(argv):
    action = argv[1] if len(argv) > 1 else ""
    dry = "--dry-run" in argv
    if action == "install":
        others = other_bridges()
        if others and not dry and not (IS_MAC and mac_loaded()):
            sys.exit("A bridge is already running (pid %s). Stop it first (Ctrl-C in "
                     "its tab), then run this again." % ", ".join(others))
        (mac_install if IS_MAC else linux_install)(dry)
    elif action == "uninstall":
        (mac_uninstall if IS_MAC else linux_uninstall)()
    elif action == "status":
        (mac_status if IS_MAC else linux_status)()
        os.system("%s %s status" % (python(), BRIDGE))
    elif action == "log":
        if IS_MAC:
            os.system("tail -n 30 %s" % MAC_LOG)
        else:
            os.system("journalctl --user -u %s -n 30 --no-pager" % LINUX_UNIT_NAME)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
