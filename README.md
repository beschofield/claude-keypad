# claude-keypad (working name)

A Raspberry Pi Pico–driven 4x4 silicone RGB keypad for keeping track of Claude sessions.

Each of the 16 keys has its own RGB LED and maps to one Claude session:

- **Lights up** when that session needs attention or has finished (similar idea to `claude-status-light`).
- **Pressing the key** jumps straight to that session.

## Orchestrator

Claude Code sessions light keys through its hooks, whether they run in Ghostty (on the Mac or over SSH on Linux) or in **T3 Code**. A press brings up the Ghostty tab, or opens the thread in T3 Code. The host integration is kept separate from the Pico firmware, so other orchestrators can be added later.

## Status

Working day to day: keypad on the Mac, Claude Code on the Linux desktop over SSH, bridge starting at login on both machines. What's left is in [NEXT_STEPS.md](NEXT_STEPS.md).

## Layout

- [`firmware/`](firmware/README.md): MicroPython for the Pico 2 W. Key states live in `firmware/states.py`.
- [`host/`](host/README.md): the Mac bridge, the Claude Code hook and the installer.

## Hardware

- Raspberry Pi Pico 2 W
- 4x4 silicone button pad with per-key RGB LEDs (Pimoroni Pico RGB Keypad Base, APA102 LEDs)

Firmware plan: [firmware/PLAN.md](firmware/PLAN.md)
