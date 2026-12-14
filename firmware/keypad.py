# Driver for the Pimoroni Pico RGB Keypad Base (4x4, APA102 LEDs, TCA9555 keys).
# Pin map from Pimoroni's pico_rgb_keypad driver. Works on Pico 2 W (none of
# these pins are used by the Wi-Fi chip).
#
# Key / LED index matches the hex labels on the pad (0-F). With the USB cable
# on the left: 0 = top-left, reading across, 15 = bottom-right. The left
# column is 0, 4, 8, C. Confirmed on hardware 2026-12-14.

from machine import Pin, SPI, I2C

NUM_KEYS = 16

_I2C_ADDR = 0x20        # TCA9555 I/O expander
_SDA, _SCL = 4, 5
_SCK, _MOSI, _CS = 18, 19, 17


class Keypad:
    def __init__(self, brightness=0.25):
        self._i2c = I2C(0, sda=Pin(_SDA), scl=Pin(_SCL), freq=400_000)
        self._spi = SPI(0, baudrate=4_000_000, sck=Pin(_SCK), mosi=Pin(_MOSI))
        self._cs = Pin(_CS, Pin.OUT, value=1)
        # APA102 frame: 4 start bytes, 4 bytes per LED, 4 end bytes.
        self._buf = bytearray(4 + NUM_KEYS * 4 + 4)
        for i in range(4):
            self._buf[-1 - i] = 0xFF
        self.brightness = brightness
        self.clear()

    # ---- LEDs -------------------------------------------------------------
    @property
    def brightness(self):
        return self._bright / 31

    @brightness.setter
    def brightness(self, value):
        # 5-bit APA102 global brightness, shared by every key.
        self._bright = max(0, min(31, int(value * 31 + 0.5)))
        for i in range(NUM_KEYS):
            self._buf[4 + i * 4] = 0b11100000 | self._bright

    def set(self, key, r, g, b):
        """Set one key's colour (0-255 each). Call show() to send it."""
        o = 4 + key * 4
        self._buf[o + 1] = b
        self._buf[o + 2] = g
        self._buf[o + 3] = r

    def fill(self, r, g, b):
        for k in range(NUM_KEYS):
            self.set(k, r, g, b)

    def clear(self):
        self.fill(0, 0, 0)
        self.show()

    def show(self):
        self._cs(0)
        self._spi.write(self._buf)
        self._cs(1)

    # ---- Keys -------------------------------------------------------------
    def read(self):
        """Return a 16-bit mask of pressed keys (bit n set = key n held)."""
        lo, hi = self._i2c.readfrom_mem(_I2C_ADDR, 0, 2)
        return ~(lo | (hi << 8)) & 0xFFFF   # keys pull low when pressed

    def pressed(self):
        """Return a list of the keys held right now."""
        m = self.read()
        return [k for k in range(NUM_KEYS) if m & (1 << k)]
