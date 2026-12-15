# Next steps

What's left after the 2026-12-14 setup. Everything else in [firmware/PLAN.md](firmware/PLAN.md) is done and running: the keypad on the Mac, the bridge starting at login on both machines, Linux Claude sessions lighting keys through the SSH tunnel (amber for permission prompts included), and key presses bringing up their Mac Ghostty tab, even from another app.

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
- **Also watch:** whether T3 stops Claude between turns. If a `SessionEnd` arrives after each turn, T3 keys get freed when they finish instead of staying green. T3 sessions aren't pid-checked for the same reason, so a thread T3 never ends only goes dark after 30 minutes.

## 3b. Check the "wait" light

Done in code (2026-12-14), not yet seen on the real pad. When Claude ends a turn while waiting on background work, its key shows `wait` (a slow teal ping) instead of green, until Claude picks up again by itself. The hook spots the wait from the tool Claude calls: T3 Code's `t3_background_wait` (T3 tells Claude to call it before ending a turn that waits on a build or Monitor), or Claude Code's `ScheduleWakeup`. See `WAIT_TOOLS` in `host/bridge_config.py` and `"wait"` in `firmware/states.py`.

- **Check:** a T3 thread that says it's watching something and will report back should ping, then go blue when it wakes up and green when it's done. `python3 host/simulate.py` shows the ping on a fake session (`project-delta`).
- **If it stays green:** Claude didn't call the wait tool that turn (T3 asks it to, but it's up to Claude). The bridge log shows `work -> wait (Stop)` when it did.
- **If it pings forever:** the wake-up never came. A long press dismisses it.

## 4. Old idle keys stick around

A session sat idle for about an hour. When it was picked back up it got a **new** key, and the old idle key stayed lit.

- **Likely causes to check:** Linux sessions are never liveness-checked by the Mac bridge (`check_alive` only checks local pids), so a session that never sends `SessionEnd` (SSH dropped, tab closed, Claude killed) keeps its key forever. Resuming may also start a new `session_id`, so the bridge sees a different session.
- **Look at:** the Mac log (`python3 host/autostart.py log`) around the time it was picked back up: does the new key have a different session id, and was there a `SessionEnd` for the old one?
- **Possible fixes:** free a key when a new session arrives from the same SSH connection or tty; or have the hook report its Claude pid so the Linux side can confirm liveness.
- **Partly covered by item 6:** stuck keys now go dark after 30 minutes, or sooner once their SSH tab is closed. They still hold their key, so 16 stuck sessions would still fill the pad.

## 5. Key presses while a session is working

Pressing a key should always be safe: bring up the session's tab without changing its light. Right now, pressing a key while Claude is working (blue) makes it go white.

- **Check:** whether the white is just the firmware's "held" feedback (`HELD_LEVEL` in `firmware/config.py`, drawn while the key is down) or a real state change in the bridge (`ACK_STATES` / `LONG_PRESS_STATES` in `host/bridge_config.py`).
- **Decide:** which states a short press acknowledges (today `done` and `err` go to idle), whether `work` and `need` keep their light, and whether the held-white feedback should stay or be subtler.

## 6. Check that quiet keys go dark

Done in code, not yet seen on the real pad. Idle and done keys now go dark after 30 minutes with no events (`LIGHTS_OFF_AFTER` in `host/bridge_config.py`). The session keeps its key, and it lights again on its next event or when you press it. On the Mac, a quiet Linux session whose SSH tab has been closed goes dark at the next check, within a minute (`TAB_CHECK_EVERY`). `need`, `work` and `err` stay lit.

- **Check:** leave a session idle for 30 minutes and see its key go dark; `python3 host/autostart.py log` should show `light off (quiet for 30 min)`. Close a Linux session's tab after it finishes, and look for `light off (its SSH tab was closed)`.
- **If a closed tab never goes dark:** the tab check only trusts a match on the exact SSH connection. If something between the Mac and Linux (NAT, a VPN, a jump host) changes the port Linux sees, it never matches and only the 30-minute timeout applies.
- **Tune:** 30 minutes is a first guess. Change `LIGHTS_OFF_AFTER` (seconds, or `None` to never go dark), then restart the bridge.
