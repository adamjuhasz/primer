"""Rebuild Primer Story Variable deterministically from the original outlines."""
from pathlib import Path
import unicodedata
import pathops
from fontTools import agl
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path

from accents import accents
from letters import GLYPHS
from marks import MARKS
from variation import variable

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "android/app/src/main/res/font/primer_story.ttf"
NAME = "Primer Story"
# OpenType timestamp for the original design, independent of local time.
STAMP = 3881260800


def name(c):
    return agl.UV2AGL.get(ord(c), f"uni{ord(c):04X}")


def outlines():
    glyphs = dict(GLYPHS)
    for char, (width, pieces) in MARKS.items():
        glyphs[char] = width, pieces if isinstance(pieces, list) else [pieces]
    glyphs.update(accents(glyphs))
    glyphs[" "] = glyphs["\u00a0"] = 245, []
    glyphs["\u2009"] = 150, []
    glyphs["\u2010"] = glyphs["\u2011"] = glyphs["-"]
    return glyphs


def shape(paths):
    result = pathops.Path()
    for d in paths:
        path = pathops.Path()
        parse_path(d, path.getPen())
        path.fillType = pathops.FillType.EVEN_ODD
        result.addPath(pathops.simplify(path, clockwise=True))
    return pathops.simplify(result, clockwise=True)


def glyph(paths):
    p = TTGlyphPen(None)
    shape(paths).draw(Cu2QuPen(p, max_err=.7))
    return p.glyph()


def kern_source(cmap):
    # Pair spacing is in design units. The boot pairs reproduce the lockup.
    pairs = {}
    def add(left, right, value):
        for a in left:
            for b in right:
                pairs[a+b] = value
    add("T", "aeocdgqs", -55)
    add("T", "uvwxy", -24)
    add("VWY", "aocdeqgs", -36)
    add("VWY", "uvynmr", -20)
    add("F", "VWTY", -13)
    add("A", "TVWY", -62)
    add("VYW", "A", -62)
    add("AT", "OQCG", -17)
    add("L", "TVWY", -59)
    add("LP", "OQCG", -11)
    add("FPT", "A", -45)
    add("P", "aeocdgq", -29)
    add("fk", "aeocdgq", -15)
    add("rywv", "ocedagq", -14)
    add("rtvfwy", ".,", -32)
    add("TVWYF", ".,", -52)
    add("oedbph", "xvwyt", -8)
    add("aindlmu", "ocedagsq", -12)
    add("r", "i", -18)
    add("i", "m", -18)
    add("m", "e", -46)
    add("e", "r", -16)
    add("P", "r", -36)
    # The terminal of f hangs over its advance. Give tall neighbours room.
    add("f", "BDEFHIKLMNPRTU", 52)
    add("f", "VYWX", 73)
    add("f", "bhkl", 60)
    add("f", "i", 38)
    add("f", "j27", 26)
    add("f", "\\`}[]™°’”'\"!%)?", 45)
    add("q", "j", 95)
    add("Qg", "j", 58)
    add("\\_{([]", "j", 92)
    add("|", "j", 55)
    add("¿¡", "j", 74)
    add(",;", "j", 16)
    add("j", "j", 19)
    add("vwy", "vwy", 13)
    add("A", "x", 12)
    add("AXKxk", "AX", 14)
    add("VYW", "VYW", 13)
    groups = {}
    for code, gn in cmap.items():
        groups.setdefault(unicodedata.normalize("NFD", chr(code))[0], []).append(gn)
    rules = []
    for (a, b), value in sorted(pairs.items()):
        lhs, rhs = " ".join(groups[a]), " ".join(groups[b])
        rules.append(f"pos [{lhs}] [{rhs}] {value};")
    source = "languagesystem DFLT dflt; languagesystem latn dflt; feature kern {\n"
    return source + "\n".join(rules) + "\n} kern;"


def regular():
    glyphs = outlines()
    cmap = {ord(c): name(c) for c in sorted(glyphs)}
    order = [".notdef", *cmap.values()]
    assert len(order) == len(set(order))
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)
    shapes = {".notdef": glyph(["M50 0 H500 V700 H50 Z M123 70 V630 H427 V70 Z"])}
    metrics = {".notdef": (550, 50)}
    for code, gn in cmap.items():
        width, paths = glyphs[chr(code)]
        gl = shapes[gn] = glyph(paths)
        gl.recalcBounds(shapes)
        metrics[gn] = width, gl.xMin
    fb.setupGlyf(shapes)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=930, descent=-245, lineGap=0)
    fb.setupNameTable(dict(familyName=NAME, styleName="Regular", fullName=NAME + " Regular",
        uniqueFontIdentifier="1.100;PRMR;PrimerStory-Variable", psName="PrimerStory-Variable",
        version="Version 1.100", manufacturer="PrimerOS",
        description="Original storybook lettering based on the Primer fox and book wordmark."))
    fb.setupOS2(sTypoAscender=930, sTypoDescender=-245, sTypoLineGap=0, usWinAscent=930,
                usWinDescent=245, sxHeight=500, sCapHeight=700, usWeightClass=400,
                fsType=0, fsSelection=0xC0, version=4, achVendID="PRMR")
    fb.setupPost(underlinePosition=-105, underlineThickness=60)
    fb.font["head"].fontRevision = 1.1
    addOpenTypeFeaturesFromString(fb.font, kern_source(cmap))
    fb.font["head"].created = fb.font["head"].modified = STAMP
    fb.font.recalcTimestamp = False
    return fb.font


def build(output=OUT):
    font = variable(regular())
    output.parent.mkdir(exist_ok=True, parents=True)
    font.save(output)
    print(f"{output.name} · {len(font.getBestCmap())} characters · {output.stat().st_size} bytes")


if __name__ == "__main__":
    build()
