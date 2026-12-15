# Settings for the Mac side: EDIT THIS FILE to change which Claude Code
# event lights which state. State names must exist in firmware/states.py.

import json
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

# A turn that ends while Claude waits on background work shows "wait" instead
# of "done", until Claude picks up again by itself. These tools mark the wait
# (matched on the end of the tool name, so MCP tools match by their own name):
#   t3_background_wait  T3 Code: "keep this thread in Working while background
#                       work runs" (waiting=false clears it)
#   ScheduleWakeup      Claude Code's own "wake me up later" (/loop)
WAIT_TOOLS = ("t3_background_wait", "ScheduleWakeup")
WAIT_STATE = "wait"

# Pressing a key (to jump to its session) moves it from the left state to the
# right one, since you've now seen it. "need" stays until Claude moves on.
ACK_STATES = {"done": "idle", "err": "idle"}
# Long press = jump and dismiss: this one also clears "need" and "wait".
LONG_PRESS_STATES = {"done": "idle", "need": "idle", "err": "idle", "wait": "idle"}

# Quiet keys go dark after this many seconds with no hook events (the session
# keeps its key and lights up again on its next event or key press).
# None = never. Every state can time out, so a key stuck on "need", "work",
# "wait" or "err" (its session vanished without a SessionEnd) clears too.
# A working session sends an event after every tool, so only a single tool
# running longer than this goes dark mid-turn, and it relights when it ends.
LIGHTS_OFF_AFTER = 30 * 60
LIGHTS_OFF_STATES = ("idle", "done", "work", "need", "wait", "err")
# Mac: these go dark as soon as their Linux SSH tab closes (the others wait
# for LIGHTS_OFF_AFTER, in case Claude is still running in tmux or similar).
TAB_CLOSED_STATES = ("idle", "done")

# What a key press does: "ghostty" brings that session's Ghostty tab to the
# front; None only logs it. Sessions started by T3 Code always open their
# thread in T3 Code instead (unless JUMP is None).
JUMP = "ghostty"

# Keys handed out to new sessions, in this order (0 = top-left).
KEY_ORDER = list(range(16))

# Hooks send events to this port on their own machine (localhost only).
# The bridge that has the keypad listens on it.
PORT = 47823

# Private, per-machine files (not in the repo).
HOME = os.path.expanduser("~/.claude-keypad")
STATUS = os.path.join(HOME, "status.json")
LOCAL_CONFIG = os.path.join(HOME, "config.json")


def _local(key, default):
    try:
        with open(LOCAL_CONFIG) as f:
            return json.load(f).get(key, default)
    except (OSError, ValueError):
        return default


# Mac only: SSH hosts whose Claude sessions should reach this keypad.
# While the keypad is plugged into the Mac, the bridge keeps one background
# `ssh -N -R` tunnel open to each, so their hooks arrive here. Use exactly
# what you type after `ssh` (e.g. "me@server" or an alias from ~/.ssh/config).
#
# Set in ~/.claude-keypad/config.json, NOT here, so host names and usernames
# never end up in the repo:   {"tunnels": ["me@server"]}
TUNNELS = _local("tunnels", [])

# Optional private key used only for the tunnels (see host/README.md for a
# key that can open this one tunnel and nothing else):
#   {"tunnels": [...], "tunnel_key": "~/.ssh/claude_keypad_tunnel"}
TUNNEL_KEY = _local("tunnel_key", None)

# T3 Code's data folder, if not the default ~/.t3 (or $T3CODE_HOME):
#   {"t3_home": "~/somewhere/else"}
T3_HOME = _local("t3_home", None)

PING_EVERY = 3        # seconds between heartbeats to the keypad
ALIVE_EVERY = 15      # seconds between checks that each session's Claude still runs
TAB_CHECK_EVERY = 60  # Mac: seconds between checks that a quiet Linux session's
                      # SSH tab is still open (closed tab = its key goes dark)
RECONNECT_EVERY = 2   # seconds between tries when the keypad is unplugged
TUNNEL_RETRY = 10     # seconds before restarting an SSH tunnel that dropped
