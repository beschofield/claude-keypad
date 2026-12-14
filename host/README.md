# Host side (Mac and Linux)

Everything here uses only the Python that's already installed. Nothing to `pip install`.

The same files run on the Mac and on the Linux desktop. The bridge runs on whichever machine the keypad is plugged into; hooks on both machines send events to `127.0.0.1:47823`. When the keypad is on the Mac, the bridge keeps an SSH tunnel to each host listed in `~/.claude-keypad/config.json` (kept out of the repo, so host names and usernames stay private), so Linux sessions' hooks reach it:

```
{"tunnels": ["me@server"]}
```

The tunnel can't type a password, so that host must accept your SSH key. Run the bridge with `--no-tunnels` to never open them. See "Two machines" in [../firmware/PLAN.md](../firmware/PLAN.md).

On Linux, your user needs to be in the `dialout` group to use the keypad's serial port.

| File | What it does |
|---|---|
| `bridge.py` | Keeps the keypad connected, gives each Claude session a key, handles key presses. `python3 host/bridge.py` to run, `python3 host/bridge.py status` to see which session is on which key. |
| `bridge_config.py` | **Edit this** to change which Claude Code event sets which state. |
| `hook.py` | What Claude Code runs on each event. Silent, always exits 0, under 80 ms, does nothing if the bridge isn't running. |
| `install.py` | Adds/removes the hooks. `--dry-run` first; makes a dated backup; `--uninstall` to remove; `--settings FILE` to target one project. |
| `ghostty.py` | Mac only. Finds the Mac tab behind an SSH session (`lsof`) and brings a Ghostty terminal to the front by its tty. Only lists tty/pid and calls `focus`: never types into a terminal or reads titles. |
| `check.py` | Quick checks for a new machine (Mac or Linux), run in a plain tab: Ghostty focus, SSH-session-to-Mac-tab lookup, serial port. Prints a report to paste back. |
| `simulate.py` | Fake Claude sessions for testing without Claude. |
| `keypad.py` | Talk to the keypad directly: `listen`, `send "S 3 need"`, `states`. |

## Try it

```
python3 host/bridge.py                 # leave running
python3 host/simulate.py               # in another tab: three fake sessions
python3 host/simulate.py --end
```

## Install the hooks

For one project only (safe for testing):

```
python3 host/install.py --settings ~/code/<project>/.claude/settings.local.json
```

For every Claude Code session on this Mac (note: `~/.claude` is shared by the desktop app and the CLI):

```
python3 host/install.py --dry-run
python3 host/install.py
```

Running sessions may need restarting to pick up new hooks.
