"""Host proofs for the shipped TrueType, independent of Android Studio."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pathops
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from PIL import Image, ImageDraw, ImageFont

from build import NAME, OUT, ROOT, build


AXES = {"wght": (300, 400, 700), "ital": (0, 0, 1)}
LABELS = (("slide to unlock", 30, 248), ("Paused", 30, 120), ("The end", 34, 320))


def instance(path, weight, italic):
    face = hb.Face(Path(path).read_bytes())
    coords = {"wght": weight, "ital": italic}
    font = hb.Font(face)
    font.set_variations(coords)
    # FreeType takes coordinates in fvar order, HarfBuzz takes tagged values.
    axes = [coords[axis.tag] for axis in face.axis_infos]
    assert len(axes) == 2
    return font, axes


def raster(path, size, axes):
    font = ImageFont.truetype(path, size)
    font.set_variation_by_axes(axes)
    return font


def shape(font, text):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf)
    return buf


def check_pairs(chars, weight=400, italic=0, path=OUT):
    """At 1 pixel per design unit, compare adjacent ink edges on every row."""
    face, axes = instance(path, weight, italic)
    font = raster(path, 1000, axes)
    origin, baseline = 320, 1000
    profiles = {}
    for char in chars:
        tile = Image.new("1", (1900, 1340))
        ImageDraw.Draw(tile).text((origin, baseline), char, font=font, fill=1, anchor="ls")
        box = tile.getbbox()
        assert bool(box) != char.isspace(), (weight, italic, char)
        left = np.full(tile.height, 9999, dtype=np.int32)
        right = -left
        if box:
            l, t, r, b = box
            assert 0 < l and r < tile.width and baseline - 930 <= t and b <= baseline + 245, (
                weight, italic, char, box)
            pixels = np.asarray(tile.crop(box))
            ink = pixels.any(axis=1)
            left[t:b] = np.where(ink, l + pixels.argmax(axis=1) - origin, 9999)
            right[t:b] = np.where(ink, r - origin - 1 - pixels[:, ::-1].argmax(axis=1), -9999)
        profiles[char] = left, right

    closest = (9999, "")
    for a in chars:
        for b in chars:
            buf = shape(face, a + b)
            first, second = buf.glyph_positions
            assert first.y_offset == second.y_offset, (a, b)
            offset = first.x_advance + second.x_offset - first.x_offset
            gap = int(np.min(profiles[b][0] - profiles[a][1])) + offset
            closest = min(closest, (gap, a + b))
    assert closest[0] >= 15, (weight, italic, closest)
    print(f"wght={weight} ital={italic}: {len(chars)**2} pairs, closest ink edges "
          f"{closest[0]} units apart in {closest[1]!r}")


def check_all_pairs(path=OUT):
    with TTFont(path) as font:
        chars = "".join(map(chr, font.getBestCmap()))
    for italic in (0, 1):
        for weight in AXES["wght"]:
            check_pairs(chars, weight, italic, path)


def check_contours(font):
    # Overlapping accents, folded serifs and pinched counters can all pass a
    # pair-spacing check. Compare the filled shapes to the authored contours.
    for weight in (300, 350, 400, 525, 700):
        for italic in (0, .5, 1):
            instance_font = instantiateVariableFont(font, {"wght": weight, "ital": italic})
            glyphs = instance_font["glyf"]
            for code, name in font.getBestCmap().items():
                glyph = glyphs[name]
                outline = pathops.Path()
                glyph.draw(outline.getPen(), glyphs)
                filled = pathops.simplify(outline, clockwise=True)
                assert len(list(filled.contours)) == glyph.numberOfContours, (weight, italic, chr(code))
    print("Contour count preserved at 15 axis combinations")


def check_labels(path=OUT):
    upright = {}
    for italic in (0, 1):
        previous = {}
        for weight in (300, 400, 525, 700):
            face, axes = instance(path, weight, italic)
            for text, size, width in LABELS:
                buf = shape(face, text)
                where = weight, italic, text
                assert buf.glyph_infos and all(g.codepoint for g in buf.glyph_infos), where
                advance = sum(p.x_advance for p in buf.glyph_positions) * size / 1000
                font = raster(path, size, axes)
                l, t, r, b = font.getbbox(text, anchor="ls")
                assert 0 < r - l <= width and 0 < b - t <= size, (where, r - l, b - t)
                assert 0 < advance <= width, (where, advance)
                mask = bytes(font.getmask(text, mode="L"))
                ink = sum(mask)
                assert ink > previous.get(text, 0), (where, previous.get(text), ink)
                previous[text] = ink
                if italic:
                    assert mask != upright[weight, text], where
                else:
                    upright[weight, text] = mask
                print(f"wght={weight} ital={italic}: {text!r} at {size}px fits "
                      f"{r - l} × {b - t}, ink {ink / 255:.1f} px²")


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
        axes = font["fvar"].axes
        assert len(axes) == 2 and "gvar" in font
        assert {a.axisTag: (a.minValue, a.defaultValue, a.maxValue) for a in axes} == AXES
        locations = {(s.coordinates["wght"], s.coordinates["ital"]) for s in font["fvar"].instances}
        assert locations == {(w, i) for w in range(300, 701, 100) for i in (0, 1)}
        check_contours(font)
        chars = "".join(map(chr, font.getBestCmap()))
    assert all(chr(i) in chars for i in range(32, 127))
    assert set("“”‘’…–—ÉíáöüőűŐŰçñ¡¿") <= set(chars)
    check_all_pairs()
    check_wordmark()
    check_labels()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to check the font")
    check()
