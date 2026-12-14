# claude-keypad (working name)

A Raspberry Pi Pico–driven 4x4 silicone RGB keypad for keeping track of Claude sessions.

Each of the 16 keys has its own RGB LED and maps to one Claude session:

- **Lights up** when that session needs attention or has finished (similar idea to `claude-status-light`).
- **Pressing the key** jumps straight to that session.

## Orchestrator

The first target is **T3 Code**. If that doesn't work out, the host side may switch to a different orchestrator, so the host integration is kept separate from the Pico firmware.

## Status

Working day to day: keypad on the Mac, Claude Code on the Linux desktop over SSH, bridge starting at login on both machines. What's left is in [NEXT_STEPS.md](NEXT_STEPS.md).

## Layout

- [`firmware/`](firmware/README.md): MicroPython for the Pico 2 W. Key states live in `firmware/states.py`.
- [`host/`](host/README.md): the Mac bridge, the Claude Code hook and the installer.

## Hardware

- Raspberry Pi Pico 2 W
- 4x4 silicone button pad with per-key RGB LEDs (Pimoroni Pico RGB Keypad Base, APA102 LEDs)

Firmware plan: [firmware/PLAN.md](firmware/PLAN.md)
