# Settings for the Mac side: EDIT THIS FILE to change which Claude Code
# event lights which state. State names must exist in firmware/states.py.

import os

# Which state a key shows after each Claude Code hook event.
# None means "this session is over": the key turns off and is freed.
EVENT_STATES = {
    "SessionStart":     "idle",
    "UserPromptSubmit": "work",
    "PostToolUse":      "work",   # also clears "need" once you've answered
    "Notification":     "need",   # only permission prompts and questions
    "Stop":             "done",
    "StopFailure":      "err",    # the turn ended on an API error
    "SessionEnd":       None,
}

# Pressing a key (to jump to its session) moves it from the left state to the
# right one, since you've now seen it. "need" stays until Claude moves on.
ACK_STATES = {"done": "idle", "err": "idle"}
# Long press = dismiss without jumping. This one also clears "need".
LONG_PRESS_STATES = {"done": "idle", "need": "idle", "err": "idle"}

# What a key press does: "ghostty" brings that session's Ghostty tab to the
# front; None only logs it. (A T3 Code option can be added here later.)
JUMP = "ghostty"

# Keys handed out to new sessions, in this order (0 = top-left).
KEY_ORDER = list(range(16))

# Hooks send events to this port on their own machine (localhost only).
# The bridge that has the keypad listens on it.
PORT = 47823

# Mac only: SSH hosts whose Claude sessions should reach this keypad.
# While the keypad is plugged into the Mac, the bridge keeps one background
# `ssh -N -R` tunnel open to each, so their hooks arrive here. Use the same
# name you type after `ssh` (an alias from ~/.ssh/config works).
TUNNELS = []          # e.g. ["puget"]

# Status file, private to your user account.
HOME = os.path.expanduser("~/.claude-keypad")
STATUS = os.path.join(HOME, "status.json")

PING_EVERY = 3        # seconds between heartbeats to the keypad
ALIVE_EVERY = 15      # seconds between checks that each session's Claude still runs
RECONNECT_EVERY = 2   # seconds between tries when the keypad is unplugged
TUNNEL_RETRY = 10     # seconds before restarting an SSH tunnel that dropped
