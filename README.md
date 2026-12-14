# claude-keypad (working name)

A Raspberry Pi Pico–driven 4x4 silicone RGB keypad for keeping track of Claude sessions.

Each of the 16 keys has its own RGB LED and maps to one Claude session:

- **Lights up** when that session needs attention or has finished (similar idea to `claude-status-light`).
- **Pressing the key** jumps straight to that session.

## Orchestrator

The first target is **T3 Code**. If that doesn't work out, the host side may switch to a different orchestrator, so the host integration is kept separate from the Pico firmware.

## Layout (planned)

- `firmware/` – Pico firmware: key matrix scanning, per-key RGB, USB serial/HID to the host
- `host/` – host-side bridge: watches session state, sends colours to the pad, handles key presses

## Hardware

- Raspberry Pi Pico 2 W
- 4x4 silicone button pad with per-key RGB LEDs (assumed: Pimoroni Pico RGB Keypad Base, APA102 LEDs)

Firmware plan: [firmware/PLAN.md](firmware/PLAN.md)
