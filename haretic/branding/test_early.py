import hashlib
import struct
import unittest
import zlib

from haretic.branding import early


class EarlySplash(unittest.TestCase):
    def setUp(self):
        frames = [zlib.compress(bytes(range(256)) * 4800)]
        frames.extend(zlib.compress(bytes([i]) * 12) for i in range(1, 60))
        payload = bytearray(248)
        for i, frame in enumerate(frames):
            struct.pack_into("<I", payload, 8 + i * 4, len(payload))
            payload.extend(frame)
        struct.pack_into("<II", payload, 0, 60, len(payload))
        self.data = struct.pack("<II4s500x", 0x58881688, len(payload), b"logo") + payload
        self.rgb = b"\x10\x20\x30" * early.PIXELS

    def test_replacement(self):
        result = early.replace_splash(self.data, self.rgb)
        self.assertEqual(result, early.replace_splash(self.data, self.rgb))
        self.assertEqual(result[:4] + result[8:516], self.data[:4] + self.data[8:516])
        frames = early.unpack(result)
        self.assertEqual(frames[1:], early.unpack(self.data)[1:])
        self.assertEqual(zlib.decompress(frames[0]), b"\x30\x20\x10\xff" * early.PIXELS)

    def test_invalid_inputs(self):
        for data, rgb in [(self.data, self.rgb[:-1]), (self.data[:-1], self.rgb),
                          (self.data[:524] + bytes(4) + self.data[528:], self.rgb),
                          (self.data[:760] + bytes(1) + self.data[761:], self.rgb)]:
            with self.assertRaises((ValueError, zlib.error)):
                early.replace_splash(data, rgb)

    def test_larger_splash_relocates_all_other_frames(self):
        rgb = hashlib.shake_256(b"Primer").digest(3 * early.PIXELS)
        result = early.replace_splash(self.data, rgb)
        self.assertGreater(len(result), len(self.data))
        self.assertEqual(early.unpack(result)[1:], early.unpack(self.data)[1:])
        pixels = early.decode_splash(early.unpack(result)[0])
        for channel in range(3):
            self.assertEqual(pixels[2 - channel::4], rgb[channel::3])
        self.assertEqual(pixels[3::4], b"\xff" * early.PIXELS)


if __name__ == "__main__":
    unittest.main()
