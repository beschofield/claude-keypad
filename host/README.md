# Host side (Mac and Linux)

Everything here uses only the Python that's already installed. Nothing to `pip install`.

The same files run on the Mac and on the Linux desktop. The bridge runs on whichever machine the keypad is plugged into; hooks on both machines send events to `127.0.0.1:47823`. When the keypad is on the Mac, the bridge keeps an SSH tunnel to each host listed in `~/.claude-keypad/config.json` (kept out of the repo, so host names and usernames stay private), so Linux sessions' hooks reach it:

```
{"tunnels": ["me@server"]}
```

The tunnel can't type a password, so it needs a key. Run the bridge with `--no-tunnels` to never open tunnels. If a login is refused, the bridge tries once, logs why, and stops until it's restarted (repeated failed logins can get a Mac blocked).

### A key that can only open this tunnel

A dedicated key with no passphrase, restricted on the server so it can't open a shell, run commands, or forward anything except `127.0.0.1:47823`. If it leaked, all it would allow is sending key-light messages. Your normal login is unchanged.

1. On the Mac, make the key:
   ```
   ssh-keygen -t ed25519 -N "" -C "claude-keypad tunnel" -f ~/.ssh/claude_keypad_tunnel
   ```
2. Add it to the server, with its restrictions (asks your password once):
   ```
   ssh me@server 'umask 077; mkdir -p ~/.ssh; read -r key; echo "restrict,port-forwarding,permitlisten=\"127.0.0.1:47823\",command=\"/bin/false\" $key" >> ~/.ssh/authorized_keys' < ~/.ssh/claude_keypad_tunnel.pub
   ```
3. Point the bridge at it in `~/.claude-keypad/config.json`:
   ```
   {"tunnels": ["me@server"], "tunnel_key": "~/.ssh/claude_keypad_tunnel"}
   ```
4. Restart the bridge. To remove the key later, delete its line (ending in `claude-keypad tunnel`) from `~/.ssh/authorized_keys` on the server. See "Two machines" in [../firmware/PLAN.md](../firmware/PLAN.md).

On Linux, your user needs to be in the `dialout` group to use the keypad's serial port.

| File | What it does |
|---|---|
| `bridge.py` | Keeps the keypad connected, gives each Claude session a key, handles key presses. `python3 host/bridge.py` to run, `python3 host/bridge.py status` to see which session is on which key. |
| `bridge_config.py` | **Edit this** to change which Claude Code event sets which state, and when quiet keys go dark (`LIGHTS_OFF_AFTER`, 30 minutes). |
| `hook.py` | What Claude Code runs on each event. Silent, always exits 0, under 80 ms, does nothing if the bridge isn't running. Sends the session's SSH connection (from its own environment, or on Linux from a parent process via `/proc`) so the Mac can find its tab. |
| `install.py` | Adds/removes the hooks. `--dry-run` first; makes a dated backup; `--uninstall` to remove; `--settings FILE` to target one project. |
| `ghostty.py` | Mac only. Finds the Mac tab behind an SSH session (`lsof`) and brings a Ghostty terminal to the front by its tty. Only lists tty/pid and calls `focus`: never types into a terminal or reads titles. |
| `t3code.py` | Mac only. For sessions T3 Code started: looks up the session's T3 thread in T3's data folder (read-only, thread ids only) and opens it with a `t3code://threads/...` link. |
| `copy_to_linux.sh` | Mac: puts the host files on the clipboard as one command to paste into a Linux shell, which unpacks them there. How the Linux copy gets updated (no GitHub there). |
| `check.py` | Quick checks for a new machine (Mac or Linux), run in a plain tab: Ghostty focus, SSH-session-to-Mac-tab lookup, serial port. Prints a report to paste back. |
| `autostart.py` | Starts the bridge at login: a LaunchAgent on the Mac, a systemd user service on Linux. `install --dry-run`, `install`, `status`, `log`, `uninstall`. |
| `simulate.py` | Fake Claude sessions for testing without Claude. |
| `keypad.py` | Talk to the keypad directly: `listen`, `send "S 3 need"`, `states`. |

## Updating the Linux copy

The Linux desktop doesn't use GitHub: copy the host files over from the Mac by pasting. On the Mac:

```
sh host/copy_to_linux.sh
```

That puts one long command on the clipboard. Paste it into a shell on Linux (your SSH tab is fine): it unpacks the files into `~/code/claude-keypad/host` and says `keypad files copied`. Hooks pick up the new files at once. The Linux bridge only matters while the keypad is plugged in there; restart it after copying with `systemctl --user restart claude-keypad-bridge`.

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

## Start the bridge at login

On each machine where the keypad might be plugged in:

```
python3 host/autostart.py install --dry-run   # see what it sets up
python3 host/autostart.py install
python3 host/autostart.py status
python3 host/autostart.py log
```

Stop a bridge you started by hand first: only one bridge can use the keypad. The bridge only uses a device that answers as the keypad, and only listens for hooks while the keypad is plugged in, so it's safe to leave running on both machines. On the Mac, the first key press after this asks again for permission to control Ghostty, because the request now comes from Python rather than Ghostty.

## When a key press doesn't bring up its tab

Check the log on the machine with the keypad (`python3 host/autostart.py log`). `no Ghostty tab found (no SSH details)` means the session's hook didn't send its SSH connection. To see what the hook finds, on the machine where Claude runs:

```
touch ~/.claude-keypad/debug           # turn on
tail ~/.claude-keypad/hook-debug.log   # one line per prompt
rm ~/.claude-keypad/debug              # turn off
```

For a T3 Code session, `no T3 thread for this session` means T3's data folder (`~/.t3`, or `t3_home` in `~/.claude-keypad/config.json`) has no thread for that Claude session id.

Each line shows the SSH connection and where it came from, Claude's pid and terminal, which app started Claude (`app`), the process chain (program names only) and how long the hook took (`ms`). The hook has a 5-second limit, so if a session start hangs longer than that, it's another hook: `/hooks` in that session lists them.
