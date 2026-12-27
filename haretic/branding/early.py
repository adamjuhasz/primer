"""Build a standalone splash from the pinned Haretic logo archive, offline."""
import argparse
import hashlib
from pathlib import Path
import struct
import zlib

SOURCE_SHA256 = "78c104027fbcfab25da366cf8630585a46926f99d28198074ed4e1d8387a9ff5"
HEADER = 512
FRAMES = 60
PIXELS = 480 * 640


def unpack(data):
    size = len(data) - HEADER
    if (data[:12] != struct.pack("<II4s", 0x58881688, size, b"logo")
            or struct.unpack_from("<II", data, HEADER) != (FRAMES, size)):
        raise ValueError("Unexpected MediaTek logo header")
    offsets = struct.unpack_from("<60I", data, HEADER + 8) + (size,)
    if offsets[0] != 8 + 4 * FRAMES or any(
            start >= end for start, end in zip(offsets, offsets[1:])):
        raise ValueError("Invalid logo offsets")
    return [data[HEADER + start:HEADER + end]
            for start, end in zip(offsets, offsets[1:])]


def decode_splash(stream):
    decoder = zlib.decompressobj()
    pixels = decoder.decompress(stream, PIXELS * 4 + 1)
    if len(pixels) != PIXELS * 4 or not decoder.eof or decoder.unused_data:
        raise ValueError("Unexpected splash stream")
    return pixels


def replace_splash(data, rgb):
    if len(rgb) != PIXELS * 3:
        raise ValueError("Expected 480x640 RGB24")
    frames = unpack(data)
    decode_splash(frames[0])
    bgra = bytearray(b"\xff" * (PIXELS * 4))
    for channel in range(3):
        bgra[2 - channel::4] = rgb[channel::3]
    splash = zlib.compress(bgra, 9)
    # Frames have independent offsets. The R1 installer and GPT both reserve
    # 0xb00000 bytes for the complete logo archive, not a fixed slot per image.
    if len(data) - len(frames[0]) + len(splash) > 0xb00000:
        raise ValueError("Splash archive exceeds the R1 logo partition")
    delta = len(splash) - len(frames[0])
    result = bytearray(data[:HEADER + 8 + 4 * FRAMES])
    for offset in (4, HEADER + 4, *range(HEADER + 12, len(result), 4)):
        value, = struct.unpack_from("<I", result, offset)
        struct.pack_into("<I", result, offset, value + delta)
    result.extend(splash)
    result.extend(b"".join(frames[1:]))
    updated = unpack(result)
    if decode_splash(updated[0]) != bgra or updated[1:] != frames[1:]:
        raise ValueError("Logo round trip failed")
    return bytes(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("rgb", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.original.open("rb") as source:
        data = source.read(1460110)
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        parser.error("Unexpected original logo archive")
    with args.rgb.open("rb") as source:
        rgb = source.read(PIXELS * 3 + 1)
    result = replace_splash(data, rgb)
    with args.output.open("xb") as output:
        output.write(result)
    print(hashlib.sha256(result).hexdigest(), args.output)


if __name__ == "__main__":
    main()
