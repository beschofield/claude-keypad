# Firmware (MicroPython, Pico 2 W)

See [PLAN.md](PLAN.md) for the design.

## One-time setup

1. Install the deploy tool: `brew install mpremote`
2. Download MicroPython for the Pico 2 W from <https://micropython.org/download/RPI_PICO2_W/>. Tested with `RPI_PICO2_W-20260824-v1.29.0.uf2` (the Arm build, not RISC-V).
3. Hold **BOOTSEL** on the Pico while plugging in USB. A drive called `RP2350` appears.
4. Copy the `.uf2` onto that drive. The Pico reboots into MicroPython and the drive disappears.

## Milestone 1: hello hardware

```
cd firmware
mpremote cp keypad.py : + run hello.py
```

Keys light one at a time in order 0–15, then show a rainbow. Pressing a key turns it white and prints its number. Ctrl-C stops it.

Check: does key 0 light at the top-left with the Pico's USB port where you expect? Write the orientation down in PLAN.md.
