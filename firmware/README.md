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

Key numbers match the hex labels on the pad. With the USB cable on the left, key 0 is top-left.

## Milestone 2: key states

```
cd firmware
mpremote cp keypad.py : + cp anim.py : + cp states.py : + run demo.py
```

Each key starts in a state; pressing it moves it to the next one. To change how states look, edit [states.py](states.py), then:

```
mpremote cp states.py : + run demo.py
```

Handy settings in `states.py`: `level` (brightness of a state), `low` (darkest point of a pulse), `speed` (seconds per cycle), and `ANIMATE = False` for colours only.

## Milestone 3: the keypad on its own

Copy everything once; after that the firmware (`main.py`) starts by itself whenever the Pico is plugged in:

```
mpremote cp keypad.py anim.py states.py config.py main.py : + reset
```

Talk to it from the Mac (standard Python, nothing to install):

```
python3 host/keypad.py states          # every state on a key, then show presses
python3 host/keypad.py listen          # just show presses
python3 host/keypad.py send "S 3 need" "S F done"
```

If nothing talks to the keypad for 10 seconds, every key clears and key 0 breathes red ("no computer connected"). Change `HOST_TIMEOUT` in `config.py` (0 turns it off).
