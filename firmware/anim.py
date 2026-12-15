# Animations and the per-key renderer.
#
# Each animation maps (time in seconds, cycle length in seconds) to a level
# between 0 and 1. The renderer multiplies that by the state's level and
# colour. To add an animation, add a function here and name it in states.py.

import math
import time

TWO_PI = 2 * math.pi


def _wave(t, speed):
    """Smooth 0 -> 1 -> 0 over one cycle."""
    return 0.5 - 0.5 * math.cos(TWO_PI * t / speed)


def _ping(t, speed):
    """A quick soft flash at the start of each cycle that fades away, like
    sonar: dark for most of the cycle."""
    p = (t % speed) / speed
    if p < 0.06:
        return p / 0.06
    return math.exp(-(p - 0.06) * 9)


# Each takes (t, speed, low): `low` is the darkest point of the cycle, 0-1.
ANIMS = {
    "off":     lambda t, s, lo: 0.0,
    "solid":   lambda t, s, lo: 1.0,
    "pulse":   lambda t, s, lo: lo + (1 - lo) * _wave(t, s),
    "breathe": lambda t, s, lo: lo + (1 - lo) * _wave(t, s),
    "blink":   lambda t, s, lo: 1.0 if (t % s) < s / 2 else lo,
    "ping":    lambda t, s, lo: lo + (1 - lo) * _ping(t, s),
}

# Default darkest point per animation, used when a state has no `low`.
DEFAULT_LOW = {"pulse": 0.35, "breathe": 0.03, "blink": 0.0, "ping": 0.04}

GAMMA = 2.2   # makes fades look even to the eye


def check(states):
    """Raise ValueError with a readable message if states.py has a mistake."""
    if "off" not in states:
        raise ValueError('states.py: there must be an "off" state')
    for name, st in states.items():
        if st.get("anim") not in ANIMS:
            raise ValueError("states.py: %s has unknown anim %r (use one of %s)"
                             % (name, st.get("anim"), ", ".join(ANIMS)))
        c = st.get("color")
        if not (isinstance(c, tuple) and len(c) == 3):
            raise ValueError("states.py: %s color must be (r, g, b)" % name)
        then = st.get("then")
        if then and then[0] not in states:
            raise ValueError("states.py: %s 'then' points at unknown state %r"
                             % (name, then[0]))


class Renderer:
    def __init__(self, pad, states, n_keys=16, animate=True):
        check(states)
        self.pad = pad
        self.states = states
        self.n = n_keys
        self.animate = animate   # False: every state shows its colour steadily
        self.solo = None         # a state name: show only key 0 in it, rest dark
        self.held = 0            # bitmask of keys being held down
        self.held_level = 0.25   # empty keys while held; also the dimmest held level
        self.held_boost = 1.5    # session keys while held: own level x this
        self._color = [None] * n_keys   # per-key colour override (C command)
        now = time.ticks_ms()
        self._cur = ["off"] * n_keys
        self._since = [now] * n_keys

    def set(self, key, name):
        if name not in self.states:
            raise ValueError("unknown state %r" % name)
        if not 0 <= key < self.n:
            raise ValueError("key out of range: %r" % key)
        if self._cur[key] != name:
            self._cur[key] = name
            self._since[key] = time.ticks_ms()
            self._color[key] = None

    def get(self, key):
        return self._cur[key]

    def set_color(self, key, rgb):
        """Override this key's colour until its state next changes."""
        self._color[key] = rgb

    def reset(self):
        for k in range(self.n):
            self.set(k, "off")

    def frame(self):
        """Work out every key's colour for this moment and send it."""
        now = time.ticks_ms()
        t = now / 1000          # shared clock, so keys in one state move together
        for k in range(self.n):
            held = self.held & (1 << k)
            if held and (self.solo or self._cur[k] == "off"):
                # Nothing on this key: dim white, so you know the press registered.
                v = int(255 * self.held_level)
                self.pad.set(k, v, v, v)
                continue
            if self.solo:
                if k:
                    self.pad.set(k, 0, 0, 0)
                    continue
                st = self.states[self.solo]
            else:
                st = self.states[self._cur[k]]
            then = st.get("then")
            if not self.solo and then and \
                    time.ticks_diff(now, self._since[k]) >= then[1] * 1000:
                self.set(k, then[0])
                st = self.states[then[0]]
            # Gamma only on the animation, so a low `level` like 0.04 stays visible.
            name = st["anim"]
            if (held or not self.animate) and name != "off":
                name = "solid"
            low = st.get("low", DEFAULT_LOW.get(name, 0.0))
            a = ANIMS[name](t, st.get("speed", 2.0), low) ** GAMMA
            lvl = st.get("level", 1.0) * a
            if held:
                # A held key keeps its own colour, just steady and a bit
                # brighter, so a press never looks like a change of state.
                lvl = min(1.0, max(lvl * self.held_boost, self.held_level))
            r, g, b = (not self.solo and self._color[k]) or st["color"]
            self.pad.set(k, int(r * lvl), int(g * lvl), int(b * lvl))
        self.pad.show()
