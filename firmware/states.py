# Key states: EDIT THIS FILE to change how the keypad looks.
#
# One row per state. The host sends state names (e.g. "S 3 need"), so a new
# row here is all it takes to add a state. Nothing else in the firmware
# hard-codes these names except "off", which must exist.
#
# Fields (all optional except color/anim):
#   color  (r, g, b), each 0-255
#   anim   "off" | "solid" | "pulse" | "breathe" | "blink" | "ping"   (see anim.py)
#   speed  seconds per cycle for pulse / breathe / blink / ping (default 2.0)
#   level  brightness for this state, 0.0-1.0                   (default 1.0)
#   low    darkest point of pulse / breathe / blink, 0.0-1.0
#          (defaults: pulse 0.35, breathe 0.03, blink 0.0, ping 0.04)
#   then   ("other_state", seconds): switch to another state after a while
#
# After editing, copy it to the Pico:   mpremote cp states.py :

STATES = {
    # no session on this key
    "off":  dict(color=(0, 0, 0),       anim="off"),

    # session exists, nothing happening
    "idle": dict(color=(255, 255, 255), anim="solid",   level=0.07),

    # Claude is working. Raise `low` to make the dark part of the pulse lighter.
    "work": dict(color=(0, 80, 255),    anim="pulse",   speed=2.5, level=0.35,
                 low=0.35),

    # needs your input or a permission: the brightest thing on the pad.
    # Raise `speed` to slow the breathing down.
    "need": dict(color=(255, 120, 0),   anim="breathe", speed=1.4, level=1.0),

    # turn over, but Claude is waiting on background work (a build, a deploy)
    # and will carry on by itself when it ends: a slow sonar ping.
    # Lower `speed` to ping more often.
    "wait": dict(color=(0, 200, 170),   anim="ping",    speed=3.0, level=0.5),

    # finished, not looked at yet; fades back to idle after 10 minutes
    "done": dict(color=(0, 255, 40),    anim="solid",   level=0.5,
                 then=("idle", 600)),

    # something went wrong
    "err":  dict(color=(255, 0, 0),     anim="blink",   speed=1.0, level=0.6),

    # shown on key 0 only, when the computer isn't talking to the keypad
    "nohost": dict(color=(255, 0, 0),   anim="breathe", speed=4.0, level=0.2),
}

# Overall brightness of the whole pad, 0.0-1.0 (APA102 global brightness).
BRIGHTNESS = 0.4

# False = colours only: every state shows its colour steadily, no animation.
ANIMATE = True
