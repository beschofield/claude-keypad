# Next steps

What's left after the 2026-12-14 setup. Everything else in [firmware/PLAN.md](firmware/PLAN.md) is done and running: the keypad on the Mac, the bridge starting at login on both machines, Linux Claude sessions lighting keys through the SSH tunnel (amber for permission prompts included), and key presses bringing up their Mac Ghostty tab.

## 1. Linux USB access (before the keypad is first plugged into Linux)

The Linux bridge is installed and waiting, but your user can't open the keypad's serial port yet.

```
sudo usermod -aG dialout $USER
```

Then log out of Linux completely (or reboot). The background service only picks up the new group once all your sessions have ended. `python3 host/check.py` on Linux should then show `in dialout group: yes`. Plug the keypad in and `python3 host/autostart.py status` should show it connected.

## 2. Jumping to tabs on Linux

With the keypad on Linux, keys light but pressing one only logs the session: Ghostty on Linux has no way to bring a given tab forward from outside.

- **Watch for:** upstream Ghostty adding a command for this. A `+present-surface` command has been proposed ([discussion #10603](https://github.com/ghostty-org/ghostty/discussions/10603)) but hadn't shipped as of Ghostty 1.4.0.
- **When it lands:** add a Linux branch to `jump()` in `host/bridge.py` and a helper next to `host/ghostty.py`. The hook would also need to record the session's Ghostty surface ID (from an environment variable Ghostty sets, if it provides one).

## 3. T3 Code support

The keypad only knows Claude Code today, through its hooks. T3 Code would be a second adapter on the host side. The firmware and the text protocol stay the same.

- **Find out first:** what T3 Code exposes for (a) "a session needs attention" and "a session finished", and (b) "open this session". Hooks, a CLI, a local API or log files would all work.
- **Then:** an adapter that turns those into the same events the bridge already takes (`UserPromptSubmit`, `Notification`, `Stop`, `SessionEnd`, sent to `127.0.0.1:47823`), and a `JUMP` option in `host/bridge_config.py` for opening a T3 session.

## 4. Old idle keys stick around

A session sat idle for about an hour. When it was picked back up it got a **new** key, and the old idle key stayed lit.

- **Likely causes to check:** Linux sessions are never liveness-checked by the Mac bridge (`check_alive` only checks local pids), so a session that never sends `SessionEnd` (SSH dropped, tab closed, Claude killed) keeps its key forever. Resuming may also start a new `session_id`, so the bridge sees a different session.
- **Look at:** the Mac log (`python3 host/autostart.py log`) around the time it was picked back up: does the new key have a different session id, and was there a `SessionEnd` for the old one?
- **Possible fixes:** free a key when a new session arrives from the same SSH connection or tty; or have the hook report its Claude pid so the Linux side can confirm liveness.
- **Partly covered by item 7:** stuck keys now go dark after 30 minutes, or sooner once their SSH tab is closed. They still hold their key, so 16 stuck sessions would still fill the pad.

## 5. Key presses while a session is working

Pressing a key should always be safe: bring up the session's tab without changing its light. Right now, pressing a key while Claude is working (blue) makes it go white.

- **Check:** whether the white is just the firmware's "held" feedback (`HELD_LEVEL` in `firmware/config.py`, drawn while the key is down) or a real state change in the bridge (`ACK_STATES` / `LONG_PRESS_STATES` in `host/bridge_config.py`).
- **Decide:** which states a short press acknowledges (today `done` and `err` go to idle), whether `work` and `need` keep their light, and whether the held-white feedback should stay or be subtler.

## 6. Some Linux sessions don't jump to their Ghostty tab

Pressing a key should bring that session's Mac Ghostty tab to the front, even from another app. One session did this reliably, but every press on the others logged `no Ghostty tab found (no SSH details)`: those sessions' hooks arrived with no `SSH_CONNECTION`, no terminal and no Claude pid, so the bridge never knew which tab to bring up. It wasn't macOS refusing to switch apps.

- **Found so far:** with debug on, a new session's hook did have `SSH_CONNECTION`, but its process lookup came back empty (`"chain": []`). The lookup ran in a background copy of the hook after the hook exited, by which time the process it started from was gone. That session also hung for about 30 seconds on its SessionStart hook; not yet known whether the keypad hook caused it.
- **Changed:** on Linux the hook now reads `/proc` directly before it exits (no background copy, no `ps`), looks further up the process tree for Claude, and, if its own environment has no `SSH_CONNECTION`, reads it from a parent process. The debug log now records how long the hook took (`ms`).
- **To try on Linux:** `git pull`, then `touch ~/.claude-keypad/debug` and start a Claude session over SSH the usual way. The hook runs from the repo, so no reinstall is needed. Each prompt adds a line to `~/.claude-keypad/hook-debug.log` showing what it found (program names only) and where the SSH details came from. Then press the key from another Mac app.
- **If a session start hangs again:** check the `ms` on its SessionStart line. A few ms means the keypad hook isn't the cause; look at the session's other hooks (`/hooks`).
- **If `ssh` is still null there:** no parent process has it. The chain in the log shows what started Claude, which says where it lost the SSH environment. When done, `rm ~/.claude-keypad/debug`.

## 7. Check that quiet keys go dark

Done in code, not yet seen on the real pad. Idle and done keys now go dark after 30 minutes with no events (`LIGHTS_OFF_AFTER` in `host/bridge_config.py`). The session keeps its key, and it lights again on its next event or when you press it. On the Mac, a quiet Linux session whose SSH tab has been closed goes dark at the next check, within a minute (`TAB_CHECK_EVERY`). `need`, `work` and `err` stay lit.

- **Check:** leave a session idle for 30 minutes and see its key go dark; `python3 host/autostart.py log` should show `light off (quiet for 30 min)`. Close a Linux session's tab after it finishes, and look for `light off (its SSH tab was closed)`.
- **If a closed tab never goes dark:** the tab check only trusts a match on the exact SSH connection. If something between the Mac and Linux (NAT, a VPN, a jump host) changes the port Linux sees, it never matches and only the 30-minute timeout applies.
- **Tune:** 30 minutes is a first guess. Change `LIGHTS_OFF_AFTER` (seconds, or `None` to never go dark), then restart the bridge.
