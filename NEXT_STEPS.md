# Next steps

What's left after the 2026-12-14 setup, updated 2026-12-15. Everything else in [firmware/PLAN.md](firmware/PLAN.md) is done and running: the keypad on the Mac, the bridge starting at login on both machines, Linux Claude sessions lighting keys through the SSH tunnel (amber for permission prompts included), and key presses bringing up their Mac Ghostty tab, even from another app. The 2026-12-15 changes (items 4, 4b and 5) are on the Pico and running on both machines.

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

## 3. T3 Code sessions: what's left to check

Working (2026-12-14). No separate adapter was needed:

- **Lights:** T3 Code (0.1.6) runs Claude Code through the Agent SDK without limiting its settings, so the hooks in `~/.claude/settings.json` already fire in T3 threads. The hook tells T3 sessions apart by T3 Code in the processes above Claude, and labels them `in T3 Code` in the log.
- **Jumping:** pressing a T3 session's key opens its thread with `t3code://threads/<environment>/<thread>`, the link T3's own notifications use (`host/t3code.py`). The Claude session id is T3's native id for the thread; the thread and environment ids come from T3's data folder (`~/.t3/userdata`), read-only, on the machine where Claude runs. That's usually Linux: T3 on the Mac drives a T3 server there. So the hook does the lookup and sends the thread with its events (it tries again on `Stop` and `Notification` in case T3 hadn't recorded the thread yet).
- **Seen working 2026-12-14:** a T3 thread running on Linux lit its key, and pressing it brought that thread up in T3 Code on the Mac.
- **Still to check:** a permission prompt: T3 answers those through the SDK, so the `Notification` hook (amber) may not fire. If it doesn't, T3 sessions won't show `need`.
- **Also watch:** whether T3 stops Claude between turns. If a `SessionEnd` arrives after each turn, T3 keys get freed when they finish instead of staying green. T3 sessions aren't pid-checked for the same reason, so a thread T3 never ends only goes dark after 30 minutes (whatever its state).

## 3b. Check the "wait" light

Done in code (2026-12-14), not yet seen on the real pad. When Claude ends a turn while waiting on background work, its key shows `wait` (a slow teal ping) instead of green, until Claude picks up again by itself. The hook spots the wait from the tool Claude calls: T3 Code's `t3_background_wait` (T3 tells Claude to call it before ending a turn that waits on a build or Monitor), or Claude Code's `ScheduleWakeup`. See `WAIT_TOOLS` in `host/bridge_config.py` and `"wait"` in `firmware/states.py`.

- **Check:** a T3 thread that says it's watching something and will report back should ping, then go blue when it wakes up and green when it's done. `python3 host/simulate.py` shows the ping on a fake session (`project-delta`).
- **If it stays green:** Claude didn't call the wait tool that turn (T3 asks it to, but it's up to Claude). The bridge log shows `work -> wait (Stop)` when it did.
- **If it pings forever:** the wake-up never came. A long press dismisses it (and brings the session up, like any press).

## 4. Old idle keys stick around

Fixed and running (2026-12-15), not yet seen happen. A session sat idle for about an hour, got a **new** key when it was picked back up, and the old key stayed lit: Linux sessions are never pid-checked from the Mac, so one that never sends `SessionEnd` (SSH dropped, `/resume`, a new session id) kept its key.

- **Now:** when a session reports its Claude pid and terminal (every event on Linux; `SessionStart`, `UserPromptSubmit`, `Stop` and `Notification` on the Mac), any older session on the same machine with the same pid or the same terminal is freed, and the new session takes over its key. The log shows `replaced by <id> (same Claude process)` or `(same terminal /dev/pts/N)`. See `replaced_by()` in `host/bridge.py`.
- **Dark keys are reused:** see 4b.
- **Check:** pick up an old session after a while, or `/resume` in the same tab: it should stay on its key, with no second key lit.
- **Not covered:** a session resumed in a *different* tab or after a new SSH login gets a new terminal, so its old key stays lit until it goes dark (item 6); then the next new session takes it.

## 4b. New sessions take dark keys first

Done and running (2026-12-15), not yet seen happen. Seen before: keys 1 and 2 were dark and a new session took key 4. Now a new session takes the first key in order that's free **or dark**, so keys stay packed at the top-left. The dark session gives up its key (`dark, key given to <id>` in the log); if it ever comes back it gets a new key like any new session. See `add()` in `host/bridge.py`.

## 5. Key presses: always jump, never change the light

Done and running (2026-12-15): firmware on the Pico, both bridges restarted, the Linux copy updated.

- **Held keys keep their colour** (seen working): pressing a blue key used to turn it white. That was only the firmware's while-held feedback, never a state change. Now a held key keeps its own colour, steady and a bit brighter (`HELD_BOOST` in `firmware/config.py`); only a key with no session shows dim white (`HELD_LEVEL`).
- **Every press jumps:** a long press (0.8 s or more) used to dismiss without jumping, and holding a key that long is easy. Now short and long presses both bring the session up. A short press also acknowledges `done` and `err` (they go to idle); a long press also clears `need` and `wait`. `work` keeps its light either way.
- **Jumping after a bridge restart:** the hook used to send a session's SSH connection and terminal only on `SessionStart` and `UserPromptSubmit`, so a session the bridge met mid-turn couldn't be jumped to until your next prompt. Now Linux sends them on every event (a few /proc reads), and the Mac also on `Stop` and `Notification`. Seen working for T3 Code: seconds after a restart, a mid-turn T3 thread's key opened its thread.
- **A miss on 2026-12-15 was the old Linux hook:** after a Mac bridge restart at 09:09, a Linux session's key found no tab until its next prompt. The Linux hook-debug log shows only prompt events until about 09:15, so the new hook wasn't on Linux yet. From 09:15 every event carried the SSH connection. (`date -r` on Linux showed 08:48 because tar kept the Mac's file times. `copy_to_linux.sh` now stamps files with the paste time.)
- **T3 threads met mid-turn:** the hook only looked up a T3 thread on prompt, `Stop` and `Notification` events, so a T3 key the bridge met mid-turn couldn't open its thread until the turn ended. On Linux it now looks on every event (about 5 ms).
- **Still to see:** a long press bringing a session up (`long press -> also dismiss` plus a `key N ->` line in the log), and a Linux Ghostty session, and a T3 thread, jumping straight after a bridge restart, before their next prompt.

## 6. Check that quiet keys go dark

Done in code, not yet seen on the real pad. Keys now go dark after 30 minutes with no events, whatever their state (since 2026-12-15: before, only idle and done did, so a key whose session vanished on `need`, `work`, `wait` or `err` stayed lit for good) (`LIGHTS_OFF_AFTER` in `host/bridge_config.py`). The session keeps its key, and it lights again on its next event or when you press it, unless a new session has taken the key in the meantime (4b): then it gets a new key on its next event. On the Mac, a quiet Linux session whose SSH tab has been closed goes dark at the next check, within a minute (`TAB_CHECK_EVERY`), if it's idle or done (`TAB_CLOSED_STATES`); other states wait for the 30 minutes, in case Claude is still running in tmux. A working session sends an event after every tool, so only a single tool call running over 30 minutes goes dark mid-turn, and its key lights again when the tool finishes.

- **Check:** leave a session idle for 30 minutes and see its key go dark; `python3 host/autostart.py log` should show `light off (quiet for 30 min)`. Close a Linux session's tab after it finishes, and look for `light off (its SSH tab was closed)`.
- **If a closed tab never goes dark:** the tab check only trusts a match on the exact SSH connection. If something between the Mac and Linux (NAT, a VPN, a jump host) changes the port Linux sees, it never matches and only the 30-minute timeout applies.
- **Tune:** 30 minutes is a first guess. Change `LIGHTS_OFF_AFTER` (seconds, or `None` to never go dark), or drop states from `LIGHTS_OFF_STATES` to keep them lit, then restart the bridge.
