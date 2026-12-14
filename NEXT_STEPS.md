# Next steps

What's left after the 2026-12-14 setup. Everything else in [firmware/PLAN.md](firmware/PLAN.md) is done and running: the keypad on the Mac, the bridge starting at login on both machines, Linux Claude sessions lighting keys through the SSH tunnel, and key presses bringing up their Mac Ghostty tab.

## 1. Confirm amber from a real permission prompt

The `need` state (amber breathing) has only been seen with simulated sessions. Real `work`, `done`, key presses and session end are all confirmed.

- **How:** in a Linux Claude session, ask for something that needs permission (e.g. a shell command you haven't allowed). The key should turn amber until you answer, then go back to blue.
- **If it doesn't:** run `python3 host/autostart.py log` on the Mac and look for a `Notification` line. If there isn't one, the prompt's notification type may not match `permission_prompt|elicitation_dialog` in `host/install.py`. Check `/hooks` in that session, and Claude Code's hook docs for the current type names.

## 2. Linux USB access (before the keypad is first plugged into Linux)

The Linux bridge is installed and waiting, but your user can't open the keypad's serial port yet.

```
sudo usermod -aG dialout $USER
```

Then log out of Linux completely (or reboot). The background service only picks up the new group once all your sessions have ended. `python3 host/check.py` on Linux should then show `in dialout group: yes`. Plug the keypad in and `python3 host/autostart.py status` should show it connected.

## 3. Jumping to tabs on Linux

With the keypad on Linux, keys light but pressing one only logs the session: Ghostty on Linux has no way to bring a given tab forward from outside.

- **Watch for:** upstream Ghostty adding a command for this. A `+present-surface` command has been proposed ([discussion #10603](https://github.com/ghostty-org/ghostty/discussions/10603)) but hadn't shipped as of Ghostty 1.4.0.
- **When it lands:** add a Linux branch to `jump()` in `host/bridge.py` and a helper next to `host/ghostty.py`. The hook would also need to record the session's Ghostty surface ID (from an environment variable Ghostty sets, if it provides one).

## 4. T3 Code support

The keypad only knows Claude Code today, through its hooks. T3 Code would be a second adapter on the host side. The firmware and the text protocol stay the same.

- **Find out first:** what T3 Code exposes for (a) "a session needs attention" and "a session finished", and (b) "open this session". Hooks, a CLI, a local API or log files would all work.
- **Then:** an adapter that turns those into the same events the bridge already takes (`UserPromptSubmit`, `Notification`, `Stop`, `SessionEnd`, sent to `127.0.0.1:47823`), and a `JUMP` option in `host/bridge_config.py` for opening a T3 session.
