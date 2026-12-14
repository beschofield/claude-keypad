# Milestone 1: hello hardware.
# Run with:  mpremote cp keypad.py : + run hello.py
#
# 1. Lights keys 0..15 one at a time, so you can see which key is which.
# 2. Shows a rainbow, one colour per key.
# 3. Press any key: it turns white while held and its number is printed.
# Ctrl-C to stop (turns the LEDs off).

import time
from keypad import Keypad, NUM_KEYS


def hue(h):
    """h in 0..1 -> (r, g, b) at full saturation."""
    h = (h % 1.0) * 6
    i = int(h)
    f = h - i
    q, t = int(255 * (1 - f)), int(255 * f)
    return [(255, t, 0), (q, 255, 0), (0, 255, t),
            (0, q, 255), (t, 0, 255), (255, 0, q)][i]


pad = Keypad(brightness=0.25)
rainbow = [hue(k / NUM_KEYS) for k in range(NUM_KEYS)]

try:
    print("Sweep: watch the keys light in order 0..15")
    for k in range(NUM_KEYS):
        pad.fill(0, 0, 0)
        pad.set(k, 255, 255, 255)
        pad.show()
        print("  key", k)
        time.sleep(0.4)

    for k in range(NUM_KEYS):
        pad.set(k, *rainbow[k])
    pad.show()
    print("Press keys (Ctrl-C to stop)")

    last = 0
    while True:
        now = pad.read()
        changed = now ^ last
        if changed:
            for k in range(NUM_KEYS):
                bit = 1 << k
                if changed & bit:
                    if now & bit:
                        print("key", k, "down")
                        pad.set(k, 255, 255, 255)
                    else:
                        print("key", k, "up")
                        pad.set(k, *rainbow[k])
            pad.show()
            last = now
        time.sleep_ms(10)
finally:
    pad.clear()
