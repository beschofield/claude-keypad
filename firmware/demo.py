# Milestone 2: try out the key states.
# Run with:  mpremote cp keypad.py : + cp anim.py : + cp states.py : + run demo.py
#
# Each key starts in a state (going through states.py in order) and its
# name is printed. Press a key to move it to the next state.
# Edit states.py, copy it again, and rerun to see changes. Ctrl-C to stop.

import time
from keypad import Keypad, NUM_KEYS
from anim import Renderer
import states

pad = Keypad(brightness=states.BRIGHTNESS)
names = list(states.STATES)
r = Renderer(pad, states.STATES, NUM_KEYS, animate=getattr(states, "ANIMATE", True))

# Spread the states across the pad, skipping "off" so every key shows something.
visible = [n for n in names if n != "off"]
for k in range(NUM_KEYS):
    r.set(k, visible[k % len(visible)])

print("States:", ", ".join(names))
for k in range(NUM_KEYS):
    print("  key %X: %s" % (k, r.get(k)))
print("Press a key to change its state (Ctrl-C to stop)")

try:
    last = 0
    while True:
        now = pad.read()
        down = now & ~last
        for k in range(NUM_KEYS):
            if down & (1 << k):
                nxt = names[(names.index(r.get(k)) + 1) % len(names)]
                r.set(k, nxt)
                print("key %X -> %s" % (k, nxt))
        last = now
        r.frame()
        time.sleep_ms(20)
finally:
    pad.clear()
