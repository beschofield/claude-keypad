#!/usr/bin/env python3
"""Add (or remove) the keypad's Claude Code hooks.

    python3 host/install.py --dry-run           show what would change, change nothing
    python3 host/install.py                     add hooks to ~/.claude/settings.json
    python3 host/install.py --uninstall         remove them again
    python3 host/install.py --settings FILE     use another settings file, e.g. one
                                                project's .claude/settings.local.json

Before changing anything it saves a dated backup next to the settings file.
Only the keypad's own hook entries are added or removed; everything else in
the file is left exactly as it was.
"""

import argparse
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "hook.py")
sys.path.insert(0, HERE)
import bridge_config as cfg   # noqa: E402

# Only these Notification types mean "Claude needs you".
NOTIFICATION_MATCHER = "permission_prompt|elicitation_dialog"


def python_path():
    # Prefer the stable `python3` on PATH (e.g. /opt/homebrew/bin/python3,
    # which survives Homebrew upgrades) over this interpreter's versioned path.
    found = shutil.which("python3")
    return found if found else sys.executable


def hook_command():
    # Isolated mode (-I -S) so nothing in the session's folder can change
    # what the hook loads, and it starts faster.
    return '"%s" -I -S "%s"' % (python_path(), HOOK)


def is_ours(entry):
    return any(HOOK in h.get("command", "") for h in entry.get("hooks", []))


def strip(settings):
    """Remove our entries. Returns how many were removed."""
    removed = 0
    hooks = settings.get("hooks", {})
    for event in list(hooks):
        before = len(hooks[event])
        hooks[event] = [e for e in hooks[event] if not is_ours(e)]
        removed += before - len(hooks[event])
        if not hooks[event]:
            del hooks[event]
    if "hooks" in settings and not settings["hooks"]:
        del settings["hooks"]
    return removed


def add(settings):
    hooks = settings.setdefault("hooks", {})
    cmd = {"type": "command", "command": hook_command(), "timeout": 5}
    for event in cfg.EVENT_STATES:
        entry = {"hooks": [dict(cmd)]}
        if event == "Notification":
            entry["matcher"] = NOTIFICATION_MATCHER
        hooks.setdefault(event, []).append(entry)
    return list(cfg.EVENT_STATES)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--settings", default="~/.claude/settings.json")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    path = os.path.abspath(os.path.expanduser(args.settings))
    if os.path.exists(path):
        try:
            with open(path) as f:
                settings = json.load(f)
        except ValueError as e:
            sys.exit("%s isn't valid JSON (%s). Nothing changed." % (path, e))
    else:
        settings = {}

    removed = strip(settings)
    added = [] if args.uninstall else add(settings)

    print("Settings file: %s" % path)
    if removed:
        print("  remove %d old keypad hook entr%s" % (removed, "y" if removed == 1 else "ies"))
    for event in added:
        extra = " (only %s)" % NOTIFICATION_MATCHER if event == "Notification" else ""
        print("  add hook: %s%s" % (event, extra))
    if added:
        print("  command: %s" % hook_command())
    if not removed and not added:
        print("  nothing to do")
        return 0
    if args.dry_run:
        print("Dry run: nothing changed.")
        return 0

    if os.path.exists(path):
        backup = "%s.keypad-backup-%s" % (path, time.strftime("%Y%m%d-%H%M%S"))
        n = 1
        while os.path.exists(backup):
            n += 1
            backup = "%s.keypad-backup-%s-%d" % (path, time.strftime("%Y%m%d-%H%M%S"), n)
        shutil.copy2(path, backup)
        print("Backup: %s" % backup)
    else:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(settings, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    print("Done. New Claude Code sessions pick this up; running ones may need a restart.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
