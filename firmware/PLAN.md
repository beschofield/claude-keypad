# Firmware plan

Status: milestones 1–4 done (2026-12-14).

## Hardware

- **Board:** Raspberry Pi Pico 2 W (RP2350 plus a CYW43439 Wi-Fi/Bluetooth chip).
- **Keypad:** Pimoroni **Pico RGB Keypad Base** (confirmed): a 4x4 silicone pad with one APA102 RGB LED per key.

Pin map, taken from Pimoroni's `pico_rgb_keypad` driver:

| Function | Bus | Pins | Notes |
|---|---|---|---|
| Keys | I2C0, 400 kHz | SDA GP4, SCL GP5 | TCA9555 expander at `0x20`. Read 2 bytes from register 0, little-endian; a pressed key reads 0 (active low). |
| LEDs | SPI0, about 4 MHz | SCK GP18, MOSI GP19, CS GP17 | 16 × APA102. CS is a plain GPIO that the driver toggles. |

None of these pins clash with the Pico 2 W's Wi-Fi chip, which uses GP23, GP24, GP25 and GP29 internally. On the W boards the onboard LED is on the Wi-Fi chip, not GP25.

APA102 frame: 4 zero bytes to start, then for each LED `0b111xxxxx` (5-bit global brightness) followed by B, G, R. End with at least 4 bytes of `0xFF`. Pimoroni's driver defaults to 50% brightness. Keep the default low, because 16 LEDs at full white close to your face is a lot.

## Split between firmware and host

The firmware knows nothing about Claude. It knows about 16 keys, each in a state, and reports key presses. Everything that depends on the orchestrator lives on the host side (`host/`):

- which session belongs to which key
- watching for "needs attention" and "finished" (Claude Code hooks, or T3 Code if it exposes them)
- jumping to the session when its key is pressed

That way, if T3 Code doesn't work out and the orchestrator changes, only the host side changes and the keypad doesn't need reflashing.

## Key states

The firmware runs the animations itself, so the host only sends state changes.

**States are meant to be edited.** All of them live in one table in `firmware/states.py`, one row per state, and nothing else in the firmware hard-codes a state name. Each row gives:

- `color`: RGB, e.g. `(255, 140, 0)`
- `anim`: one of a small set of animations in `anim.py`: `solid`, `pulse`, `breathe`, `blink`, `off`
- `speed`: cycle length in seconds
- `level`: brightness for that state, 0.0–1.0
- `low`: optional, the darkest point of a pulse / breathe / blink
- `then`: optional, a state to fall back to and after how long (e.g. `done` → `idle` after 10 min)

A single `ANIMATE = False` in `states.py` switches the whole pad to colours only, with no animation.

```python
STATES = {
    "off":  dict(color=(0, 0, 0),       anim="off"),
    "idle": dict(color=(255, 255, 255), anim="solid",   level=0.05),
    "work": dict(color=(0, 80, 255),    anim="pulse",   speed=2.0, level=0.4),
    "need": dict(color=(255, 140, 0),   anim="breathe", speed=1.2, level=1.0),
    "done": dict(color=(0, 255, 60),    anim="solid",   level=0.6),
    "err":  dict(color=(255, 0, 0),     anim="blink",   speed=0.8, level=0.6),
}
```

Changing a colour, an animation or a timing means editing a row. Adding a state means adding a row and copying the file to the board with `mpremote`, with no other code changes. The host can send any state name in the table, and an unknown name gets `ERR`. Which Claude events map to which state is set separately on the host side, so it can be changed without touching the keypad.

The first set of states:

| State | Meaning | Look (first pass) |
|---|---|---|
| `off` | no session on this key | dark |
| `idle` | session exists, nothing happening | very dim white |
| `work` | session running | slow blue pulse |
| `need` | needs your input or a permission | amber breathing, brightest of all |
| `done` | finished, not looked at yet | solid green; drops to `idle` after you press the key |
| `err` | session errored or the host lost it | red |

A `need` should beat everything else visually, since it's the reason the pad exists. The colours match the status light: blue for working, amber for needs you, green for ready.

## Protocol

Line-based ASCII so you can test it by hand from a terminal. One message per line, `\n`-terminated. Keys are numbered 0–15 and match the hex labels on the pad (0–F). With the Pico's USB cable on the left, the left column is 0, 4, 8, C, so key 0 is top-left and numbers read across (confirmed on hardware 2026-12-14).

Host → keypad:

```
S <key> <state>          set a key's state           e.g. S 3 need
S * off                  all keys
B <0-31>                 global brightness
C <key> <rrggbb>         optional: override colour (e.g. a per-project tint)
PING                     heartbeat; keypad replies PONG
```

Keypad → host:

```
HELLO claude-keypad <fw-version>   on boot / connect
P <key>                            short press  -> jump to that session
L <key>                            long press (~1 s) -> jump to it and dismiss / clear that key
PONG
ERR <text>                         bad command
```

Heartbeat: if the host goes quiet for about 10 seconds, the keypad shows a "no host" pattern (for example one dim red key) instead of stale states. That avoids a green key that looks finished hours after the host died.

## Transport

The protocol above stays the same however it's carried.

1. **Phase 1: USB serial (CDC).** Simplest and nothing to configure. It's the same idea as the status light.
2. **Phase 2: Wi-Fi.** The Pico 2 W can listen on the network (TCP line socket or tiny HTTP). This fixes the status light's open problem: hooks running on a remote machine (charon) can talk to the keypad directly, without a bridge on the desk computer. The **jump to session** part still needs something running on the computer whose screen you're using. So phase 2 probably means hooks → keypad over Wi-Fi, keypad → desk agent for key presses.

## Language

Recommendation: **MicroPython**.

- Good `asyncio` for running key scanning, animations and the serial/Wi-Fi link at once.
- Mature network stack on the Pico 2 W for phase 2.
- `mpremote` lets code be copied and run from the command line, so Claude can deploy and test without dragging files around.
- Driving the keypad base takes about 40 lines (SPI out, I2C in), so Pimoroni's library isn't needed. Stock Raspberry Pi MicroPython works.

Alternatives: CircuitPython (drag-and-drop editing on a USB drive, very friendly, but weaker async and networking), or the C/C++ SDK (fastest, but slower to iterate, and none of this needs the speed).

## Firmware layout (MicroPython)

```
firmware/
  main.py        boot: start the tasks
  states.py      the editable state table (see Key states)
  keypad.py      TCA9555 scan + debounce, APA102 write
  anim.py        the animation functions, ~50 fps frame loop
  link.py        protocol parser; USB serial now, Wi-Fi later
  config.py      brightness, timings, Wi-Fi settings (secrets kept out of git)
```

Tasks:

- **scan** every 10 ms: read the 16 key bits, debounce (about 20 ms), and detect short and long presses
- **render** about every 20 ms: work out each key's colour from its state and time, then push one APA102 frame
- **link**: read lines, apply commands, send `P`/`L` events, track the heartbeat

## Milestones

1. ✅ **Hello hardware:** flash MicroPython on the Pico 2 W, light all 16 keys, print key numbers when pressed. This confirms the pin map and the key numbering.
2. ✅ **States and animations:** all six states, test them with a local script.
3. ✅ **Serial protocol:** `S`/`B`/`PING` in, `P`/`L` out. Drive it by hand from a terminal.
4. ✅ **Claude Code host bridge:** Claude Code hooks (`SessionStart`, `UserPromptSubmit`, `Notification`, `Stop`, `SessionEnd`) tell a small host program which session changed. It gives each session a key and sends `S <key> <state>`. Hooks live in `~/.claude/settings.json`, so they apply to any Claude Code account signed in on this Mac, the work one included.
5. ✅ **Jump to a Claude Code session in Ghostty (Mac):** `P <key>` brings that session's Ghostty tab to the front. Verified 2026-12-14 with `host/check.py`: local tab by tty, and a Linux SSH session traced to its Mac tab by port (`matched ssh by port`) and focused.
6. 🔶 **Two machines:** built and tested on the Mac with simulated remote sessions: hooks over localhost TCP, the Mac bridge's SSH tunnel (hosts in the private `~/.claude-keypad/config.json`), SSH-session → Mac-tab matching, Linux serial support. `host/check.py` passed on both machines, and the tunnel (dedicated restricted key) carried simulated Linux sessions to the Mac keypad, with a key press bringing up the Linux SSH tab (2026-12-14). Real Claude hooks installed on Linux (`~/.claude/settings.json`) drove the Mac keypad, and a key press brought up the Linux session's Mac tab (2026-12-14). Bridge autostart (`host/autostart.py`) installed and running on the Mac and on Linux (2026-12-14). Still to do: see a real `need` (permission prompt); `dialout` group on Linux before the keypad is first plugged in there (LaunchAgent on the Mac, systemd user service on Linux). See "Two machines".
6b. **Wi-Fi transport** (optional later; less needed now the SSH tunnel covers the remote case).
7. **T3 Code** (later): add a second host adapter for T3 Code. Firmware and protocol stay the same.

## Two machines (decided 2026-12-14)

The work Claude Code runs on a **Linux desktop**. Usually it's reached by SSH from **Ghostty on the MacBook**; sometimes it's used directly, in **Ghostty on Linux**. Claude runs straight in the shell (no tmux). The keypad moves between the two machines, so both setups must work:

| Keypad plugged into | Bridge runs on | Claude sessions it sees | Key press does |
|---|---|---|---|
| **MacBook** | Mac | Linux sessions over SSH, plus any local Mac sessions | brings the Mac Ghostty tab holding that SSH session to the front |
| **Linux desktop** | Linux | local Linux sessions | lights only for now: Linux Ghostty can't yet bring a given tab forward from outside (a `+present-surface` command is proposed upstream, not shipped) |

**One bridge program, installed on both machines.** It runs all the time (LaunchAgent on the Mac, systemd user service on Linux) and watches for the keypad. Only the bridge that **has the keypad** takes part:

- **Hooks always send to `127.0.0.1:47823`** on the machine they run on, over TCP. If nothing is listening, the connection is refused at once and the hook exits silently.
- **The bridge with the keypad claims that port.** On Linux it listens on it directly. On the Mac it listens locally *and* keeps one background SSH tunnel open (`ssh -N -R 127.0.0.1:47823:127.0.0.1:47823 <linux-host>`), so Linux hooks reach the Mac. When the keypad is unplugged, the bridge closes the port and the tunnel, and the other machine's bridge can take over when the keypad is plugged in there.
- Moving the keypad starts with a blank pad: each session reappears on its next event.

**Matching an SSH session to its Mac Ghostty tab.** The hook sends `SSH_CONNECTION` (`client_ip client_port server_ip server_port`) from Claude's environment. On the Mac, the bridge finds the local `ssh` process using that client port (`lsof`), then that process's tty, then focuses the Ghostty terminal with that tty. Works as long as nothing rewrites ports between the two machines; if a VPN does, it falls back to the only `ssh` connection to that server, and does nothing if there are several.

**Remote sessions skip the "is Claude still running?" check**, since their process numbers belong to the other machine. They're freed by `SessionEnd`, or when a newer session starts in the same Claude process or the same terminal on that machine (the newer one takes over the key). New sessions take the first key that's free or dark, so a dark session gives up its key (and gets a new one if it comes back).

## Jumping to a session (Ghostty)

Claude Code sessions run in **Ghostty** (1.4.0 on this Mac). Ghostty has its own AppleScript commands (`macos-applescript` is on by default). Each `terminal` has `id`, `name`, `working directory`, `pid` and **`tty`**, and there's a `focus` command that brings a terminal's window and tab to the front.

How it fits together:

1. **Hook records the tty.** On `SessionStart`, the hook reads its `session_id` from stdin and finds the tty of the Claude Code process that started it (`ps -o tty= -p $PPID`, walking up the process tree if needed). It reports `session_id → tty` to the host bridge.
2. **Bridge gives the session a key** and remembers its tty.
3. **Key press → focus.** On `P <key>`, the bridge runs:
   ```applescript
   tell application "Ghostty"
     focus (first terminal whose tty is "/dev/ttys003")
   end tell
   ```
   It falls back to matching `working directory` if the tty isn't found.

macOS asks once to let the bridge control Ghostty (Privacy & Security → Automation). The focus script matches the tty with or without `/dev/`, so either format works; `check.py` reports which one Ghostty uses. Sessions that aren't in a terminal (e.g. the desktop app) are skipped. If no terminal has the tty, it falls back to the one Ghostty terminal in the session's folder, and does nothing if there are several.

## Testing on the work setup

All planning and building happens here (personal). The work setup is only for short test runs, and the results get pasted back here. No extra Claude session is opened in Ghostty, and the work flow isn't interrupted.

**Rules for anything that touches the work setup:**

- Hooks must never slow down or break a Claude session. They exit 0 whatever happens, finish in well under 100 ms, and do nothing if the keypad or bridge isn't running.
- `install.sh` backs up `~/.claude/settings.json` before changing it, adds only the keypad's hook entries, and prints exactly what it changed. `uninstall.sh` removes those entries and nothing else.
- Nothing ever types into a terminal. The only Ghostty control used is `focus`, to bring a tab forward.

**Test steps, each one separate and quick:**

1. **Keypad only** (no Claude involved): plug in the Pico and run `python3 host/keypad.py states` in an ordinary shell tab. Every key lights in a state and presses are printed.
2. **Ghostty and SSH checks** (no Claude involved): on Linux, in an SSH session from the Mac, `python3 host/check.py` reports Python, `ps`, serial port and SSH details, and prints a command for the Mac. On the Mac, in a plain Ghostty tab, `python3 host/check.py` checks Ghostty focus, and `python3 host/check.py ssh "..."` checks that the SSH session's Mac tab can be found and brought forward. Only ttys and process numbers are read, never titles or contents. This is when macOS asks for permission to control Ghostty, and it asks on behalf of the terminal app running the script, not the Claude app.
3. **Hooks:** `python3 host/install.py`, use Claude Code normally for a few minutes, check the keys follow along, then `python3 host/install.py --uninstall` if anything is off. The report gets pasted back here.

Optional: if a fully separate personal Claude Code is ever wanted on the same machine, `CLAUDE_CONFIG_DIR=~/.claude-personal claude` gives one with its own login and settings, without touching the work login. Not needed for the steps above.

## Where it's built vs. where it runs

It's built and planned in this personal setup and kept on the personal GitHub. The work Claude Code only *runs* it, which costs no work tokens: hooks are plain shell commands that Claude Code runs locally, with no model call.

Setting it up on the work install should be one step:

```
git clone https://github.com/beschofield/claude-keypad && python3 claude-keypad/host/install.py --dry-run
```

`host/install.py` merges the keypad hooks into `~/.claude/settings.json` without touching other settings, with a dated backup, and `--uninstall` takes them back out. Still to do: start the bridge automatically at login (a macOS LaunchAgent).

**Shared settings on this Mac:** `~/.claude` is used by every Claude Code here: the desktop app's Code tab (personal) and the CLI in Ghostty (work). Hooks installed there light keys for both. During development they're installed per project instead (`--settings <project>/.claude/settings.local.json`).

## Open questions

- How should sessions map to keys: first free key, a fixed key per project, or user-assigned?
- With more than 16 sessions, what happens: ignore the extras, or one key shows "more"?
- ✅ Long press to dismiss: every press jumps now (2026-12-15); a long press also dismisses.
- Does the work account's admin push settings that turn hooks off? Nothing on this Mac does today, but an organization can also set this from the server. Test early with one hook.
- Later, for T3 Code: what does it expose for (a) "session needs attention / finished" and (b) "open this session"?
