# Behaviour settings (looks live in states.py).

VERSION = "0.3.0"

# Seconds without any message from the computer before the keypad gives up
# on it: every key is cleared and key 0 shows the "nohost" state.
# 0 turns this off (handy when typing commands by hand).
HOST_TIMEOUT = 10

# Hold a key this long (ms) to send L (long press) instead of P.
LONG_PRESS_MS = 800

# While a key is held you can see it registered: a key with a session keeps
# its own colour, held steady at HELD_BOOST times its state's level; a key
# with no session shows white at HELD_LEVEL (also the dimmest a held key gets).
HELD_LEVEL = 0.25
HELD_BOOST = 1.5
