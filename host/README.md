# Host side (Mac)

Everything here uses only the Python that's already installed. Nothing to `pip install`.

| File | What it does |
|---|---|
| `bridge.py` | Keeps the keypad connected, gives each Claude session a key, handles key presses. `python3 host/bridge.py` to run, `python3 host/bridge.py status` to see which session is on which key. |
| `bridge_config.py` | **Edit this** to change which Claude Code event sets which state. |
| `hook.py` | What Claude Code runs on each event. Silent, always exits 0, under 80 ms, does nothing if the bridge isn't running. |
| `install.py` | Adds/removes the hooks. `--dry-run` first; makes a dated backup; `--uninstall` to remove; `--settings FILE` to target one project. |
| `ghostty.py` | Brings a Ghostty terminal to the front by its tty. Only lists tty/pid and calls `focus`: never types into a terminal or reads titles. |
| `check.py` | Quick Ghostty check for a new Mac: run it in a plain Ghostty tab and paste the report back. |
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
