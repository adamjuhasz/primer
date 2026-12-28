"""Host proofs for the shipped TrueType, independent of Android Studio."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

from build import NAME, OUT, ROOT, build


def check_pairs(chars):
    """At 1 pixel per design unit, compare adjacent ink edges on every row."""
    face = hb.Font(hb.Face(OUT.read_bytes()))
    font = ImageFont.truetype(OUT, 1000)
    profiles = {}
    for char in chars:
        tile = Image.new("1", (1450, 1200))
        ImageDraw.Draw(tile).text((160, 930), char, font=font, fill=1, anchor="ls")
        pixels = np.asarray(tile)
        ink = pixels.any(axis=1)
        assert ink.any() != char.isspace(), repr(char)
        left = np.where(ink, pixels.argmax(axis=1) - 160, 9999)
        right = np.where(ink, 1289 - pixels[:, ::-1].argmax(axis=1), -9999)
        profiles[char] = left, right

    closest = (9999, "")
    for a in chars:
        for b in chars:
            buf = hb.Buffer()
            buf.add_str(a + b)
            buf.guess_segment_properties()
            hb.shape(face, buf)
            first, second = buf.glyph_positions
            offset = first.x_advance + second.x_offset - first.x_offset
            gap = int(np.min(profiles[b][0] - profiles[a][1])) + offset
            closest = min(closest, (gap, a + b))
    assert closest[0] >= 15, closest
    print(f"{len(chars)**2} pairs, closest ink edges {closest[0]} units apart in {closest[1]!r}")


def check_wordmark():
    # Fixed logo position on the original R1 boot canvas. Compare binary masks.
    with Image.open(ROOT / "Primer-Boot.png") as boot:
        assert boot.size == (480, 640)
        target = np.asarray(boot)[391:468, 89:396, 0] > 127
    tile = Image.new("L", (307, 77))
    font = ImageFont.truetype(OUT, 92.5)
    ImageDraw.Draw(tile).text((0, 70), "Primer", font=font, fill=255, anchor="ls")
    ink = np.asarray(tile) > 127
    ratio = (ink & target).sum() / (ink | target).sum()
    assert ratio >= .88, ratio
    print(f"Boot wordmark intersection over union {ratio:.2%}")


def check():
    with TemporaryDirectory() as scratch:
        rebuilt = Path(scratch) / OUT.name
        build(rebuilt)
        assert OUT.read_bytes() == rebuilt.read_bytes(), "Rebuild the Android resource"
    with TTFont(OUT, checkChecksums=2) as font:
        assert font["name"].getDebugName(1) == NAME
        assert font["head"].unitsPerEm == 1000
        assert font["head"].yMin >= font["hhea"].descent
        assert font["head"].yMax <= font["hhea"].ascent
        chars = "".join(map(chr, font.getBestCmap()))
    assert all(chr(i) in chars for i in range(32, 127))
    assert set("“”‘’…–—ÉíáöüőűŐŰçñ¡¿") <= set(chars)
    check_pairs(chars)
    check_wordmark()
    for text, size, width in (("slide to unlock", 30, 248), ("Paused", 30, 120), ("The end", 34, 320)):
        face = ImageFont.truetype(OUT, size)
        l, t, r, b = face.getbbox(text, anchor="ls")
        assert 0 < r - l <= width and 0 < b - t <= size, text
        print(f"{text!r} at {size}px fits {r - l} × {b - t}")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to check the font")
    check()
