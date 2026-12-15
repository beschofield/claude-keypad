#!/usr/bin/env python3
"""Pretend to be Claude Code: run hook.py with fake events, no Claude needed.

    python3 host/simulate.py          four fake sessions go through their states
    python3 host/simulate.py --fast   same, quicker
    python3 host/simulate.py --end    end the fake sessions (frees their keys)

Needs the bridge running. Also prints how long each hook call took.
"""

import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "hook.py")

SESSIONS = {"sim-aaaa-1111": "/tmp/project-alpha",
            "sim-bbbb-2222": "/tmp/project-beta",
            "sim-cccc-3333": "/tmp/project-gamma",
            "sim-dddd-4444": "/tmp/project-delta"}

WAIT = {"tool_name": "mcp__t3-code__t3_background_wait",
        "tool_input": {"taskIds": ["sim-task"]}}

SCRIPT = [
    ("sim-aaaa-1111", "SessionStart"),
    ("sim-bbbb-2222", "SessionStart"),
    ("sim-cccc-3333", "SessionStart"),
    ("sim-dddd-4444", "UserPromptSubmit"),
    ("sim-aaaa-1111", "UserPromptSubmit"),
    ("sim-bbbb-2222", "UserPromptSubmit"),
    ("sim-aaaa-1111", "Notification"),     # alpha asks for permission
    ("sim-cccc-3333", "UserPromptSubmit"),
    ("sim-bbbb-2222", "Stop"),             # beta finishes
    ("sim-aaaa-1111", "PostToolUse"),      # alpha's permission answered
    ("sim-cccc-3333", "StopFailure"),      # gamma hits an error
    ("sim-dddd-4444", "PostToolUse", WAIT),  # delta starts waiting on a build
    ("sim-dddd-4444", "Stop"),             # delta's turn ends: it pings (wait)
    ("sim-aaaa-1111", "Stop"),             # alpha finishes
]


def fire(sid, event, extra=None):
    payload = {"session_id": sid, "hook_event_name": event, "cwd": SESSIONS[sid],
               **(extra or {})}
    env = dict(os.environ)
    if "--remote" in sys.argv:
        # Look like a session SSH'd in from elsewhere (fake address, so
        # pressing its key reports "no ssh to ... on this Mac").
        env["SSH_CONNECTION"] = "192.0.2.10 50000 192.0.2.20 22"
        env["KEYPAD_TEST_HOST"] = "fake-linux"
    t = time.monotonic()
    subprocess.run([sys.executable, "-I", "-S", HOOK], input=json.dumps(payload),
                   text=True, capture_output=True, timeout=5, env=env)
    ms = (time.monotonic() - t) * 1000
    print("  %-14s %-17s hook took %3.0f ms" % (sid, event, ms), flush=True)
    return ms


def main(argv):
    if "--end" in argv:
        for sid in SESSIONS:
            fire(sid, "SessionEnd")
        return 0
    pause = 0.6 if "--fast" in argv else 2.0
    times = []
    for sid, event, *extra in SCRIPT:
        times.append(fire(sid, event, *extra))
        time.sleep(pause)
    print("slowest hook call: %.0f ms" % max(times))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
