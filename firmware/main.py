# Keypad firmware: runs automatically when the Pico powers up.
#
# Talks plain text over USB serial, one message per line (see PLAN.md):
#   computer -> keypad:  S <key|*> <state>   B <0-31>   C <key> <rrggbb>
#                        PING   HELLO
#   keypad -> computer:  HELLO claude-keypad <version>   P <key>   L <key>
#                        PONG   ERR <text>
# Keys are 0-15 (decimal) or a single hex digit 0-F, matching the pad labels.

import sys
import time
import asyncio

import config
import states
from keypad import Keypad, NUM_KEYS
from anim import Renderer

pad = Keypad(brightness=states.BRIGHTNESS)
r = Renderer(pad, states.STATES, NUM_KEYS, animate=getattr(states, "ANIMATE", True))
r.held_level = config.HELD_LEVEL
r.held_boost = getattr(config, "HELD_BOOST", 1.5)

_last_host = None   # ticks_ms of the last message from the computer


def send(line):
    sys.stdout.write(line + "\n")


def hello():
    send("HELLO claude-keypad %s" % config.VERSION)


def _key(s):
    try:
        k = int(s)
    except ValueError:
        k = int(s, 16) if len(s) == 1 else -1
    if not 0 <= k < NUM_KEYS:
        raise ValueError("bad key %r" % s)
    return k


def handle(line):
    global _last_host
    parts = line.split()
    if not parts:
        return
    _last_host = time.ticks_ms()
    r.solo = None
    op = parts[0].upper()
    try:
        if op == "S" and len(parts) == 3:
            keys = range(NUM_KEYS) if parts[1] == "*" else [_key(parts[1])]
            for k in keys:
                r.set(k, parts[2])
        elif op == "B" and len(parts) == 2:
            v = int(parts[1])
            if not 0 <= v <= 31:
                raise ValueError("brightness is 0-31")
            pad.brightness = v / 31
        elif op == "C" and len(parts) == 3:
            h = parts[2].lstrip("#")
            if len(h) != 6:
                raise ValueError("colour is rrggbb")
            r.set_color(_key(parts[1]),
                        (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)))
        elif op == "PING":
            send("PONG")
        elif op == "HELLO":
            hello()
        else:
            raise ValueError("unknown command %r" % line)
    except (ValueError, IndexError) as e:
        send("ERR %s" % e)


async def link():
    hello()
    reader = asyncio.StreamReader(sys.stdin)
    while True:
        line = await reader.readline()
        if isinstance(line, bytes):
            line = line.decode()
        handle(line.strip())


async def watchdog():
    """Clear stale states if the computer goes quiet."""
    while True:
        if config.HOST_TIMEOUT and not r.solo:
            quiet = _last_host is None or \
                time.ticks_diff(time.ticks_ms(), _last_host) > config.HOST_TIMEOUT * 1000
            if quiet:
                r.reset()
                r.solo = "nohost"
        await asyncio.sleep_ms(500)


async def scan():
    """Read the keys every 10 ms, debounce, and report presses."""
    stable = 0          # debounced key mask
    cand, count = 0, 0  # candidate mask and how many reads it has held
    down_at = [None] * NUM_KEYS
    long_sent = [False] * NUM_KEYS
    while True:
        try:
            m = pad.read()
        except OSError:
            m = cand
        if m == cand:
            count += 1
        else:
            cand, count = m, 0
        now = time.ticks_ms()
        if count >= 2 and m != stable:      # held steady for ~20 ms
            changed = m ^ stable
            for k in range(NUM_KEYS):
                bit = 1 << k
                if changed & bit:
                    if m & bit:
                        down_at[k] = now
                        long_sent[k] = False
                    else:
                        if down_at[k] is not None and not long_sent[k]:
                            send("P %d" % k)
                        down_at[k] = None
            stable = m
            r.held = stable
        for k in range(NUM_KEYS):
            if down_at[k] is not None and not long_sent[k] and \
                    time.ticks_diff(now, down_at[k]) >= config.LONG_PRESS_MS:
                send("L %d" % k)
                long_sent[k] = True
        await asyncio.sleep_ms(10)


async def render():
    while True:
        r.frame()
        await asyncio.sleep_ms(20)


async def run():
    await asyncio.gather(link(), watchdog(), scan(), render())


try:
    asyncio.run(run())
finally:
    pad.clear()
