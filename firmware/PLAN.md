# Firmware plan

Status: draft, 2026-12-14. Nothing built yet.

## Hardware

- **Board:** Raspberry Pi Pico 2 W (RP2350 plus a CYW43439 Wi-Fi/Bluetooth chip).
- **Keypad:** assumed to be the Pimoroni **Pico RGB Keypad Base**: a 4x4 silicone pad with one APA102 RGB LED per key. *Confirm this.*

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

Line-based ASCII so you can test it by hand from a terminal. One message per line, `\n`-terminated. Keys are numbered 0–15, starting top-left and reading across (confirm which way is "up" once it's in hand).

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
L <key>                            long press (~1 s) -> dismiss / clear that key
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
  keypad.py      TCA9555 scan + debounce, APA102 write
  anim.py        per-state animations, ~50 fps frame loop
  link.py        protocol parser; USB serial now, Wi-Fi later
  config.py      brightness, timings, Wi-Fi settings (secrets kept out of git)
```

Tasks:

- **scan** every 10 ms: read the 16 key bits, debounce (about 20 ms), and detect short and long presses
- **render** about every 20 ms: work out each key's colour from its state and time, then push one APA102 frame
- **link**: read lines, apply commands, send `P`/`L` events, track the heartbeat

## Milestones

1. **Hello hardware:** flash MicroPython on the Pico 2 W, light all 16 keys, print key numbers when pressed. This confirms the pin map and the key numbering.
2. **States and animations:** all six states, test them with a local script.
3. **Serial protocol:** `S`/`B`/`PING` in, `P`/`L` out. Drive it by hand from a terminal.
4. **Minimal host bridge:** Claude Code hooks → set key state; key press → print which session. Proves the loop before T3 Code.
5. **Jump to session:** wire `P <key>` to actually focus the session in T3 Code (needs research into what T3 Code exposes).
6. **Wi-Fi transport** (phase 2).

## Open questions

- Is the keypad the Pimoroni Pico RGB Keypad Base?
- How should sessions map to keys: first free key, a fixed key per project, or user-assigned?
- With more than 16 sessions, what happens: ignore the extras, or one key shows "more"?
- Long press to dismiss: useful, or should every press just jump?
- What does T3 Code expose for (a) "session needs attention / finished" and (b) "open this session"? This decides whether milestone 5 works with T3 Code or needs a different orchestrator.
