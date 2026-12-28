"""Export editable Primer Story masters. Run fontmake -m PrimerStory.designspace -o variable."""
import argparse
from pathlib import Path

from fontTools.designspaceLib import AxisLabelDescriptor
from fontTools.pens.pointPen import ReverseContourPointPen
from ufoLib2 import Font

from build import NAME, kern_source, regular
from variation import WEIGHTS, designspace


def master(source):
    font = source.font
    ufo = Font()
    info = ufo.info
    info.familyName = NAME
    info.styleName = source.name
    info.unitsPerEm = font["head"].unitsPerEm
    info.ascender = info.openTypeHheaAscender = font["hhea"].ascent
    info.descender = info.openTypeHheaDescender = font["hhea"].descent
    info.openTypeHheaLineGap = font["hhea"].lineGap
    os2 = font["OS/2"]
    info.capHeight = os2.sCapHeight
    info.xHeight = os2.sxHeight
    info.openTypeOS2WeightClass = os2.usWeightClass
    info.openTypeOS2VendorID = os2.achVendID
    info.openTypeOS2TypoAscender = os2.sTypoAscender
    info.openTypeOS2TypoDescender = os2.sTypoDescender
    info.openTypeOS2TypoLineGap = os2.sTypoLineGap
    info.openTypeOS2WinAscent = os2.usWinAscent
    info.openTypeOS2WinDescent = os2.usWinDescent
    info.openTypeOS2Selection = [7]
    info.openTypeOS2Type = []
    info.openTypeNameManufacturer = font["name"].getDebugName(8)
    info.openTypeNameDescription = font["name"].getDebugName(10)
    info.versionMajor, info.versionMinor = divmod(round(font["head"].fontRevision * 1000), 1000)
    info.postscriptUnderlinePosition = font["post"].underlinePosition
    info.postscriptUnderlineThickness = font["post"].underlineThickness
    if source.location["Italic"]:
        info.italicAngle = -11.31
    if source.name == "Regular":
        info.postscriptFontName = font["name"].getDebugName(6)
        info.openTypeNameUniqueID = font["name"].getDebugName(3)

    # Keep quadratic knots and implied points identical across masters. UFO
    # outlines wind opposite to glyf and fontmake reverses them on TTF output.
    ufo.glyphOrder = font.getGlyphOrder()
    for name in ufo.glyphOrder:
        glyph = ufo.newGlyph(name)
        glyph.width = font["hmtx"][name][0]
        pen = ReverseContourPointPen(glyph.getPointPen())
        font["glyf"][name].drawPoints(pen, font["glyf"])
    cmap = font.getBestCmap()
    for code, name in cmap.items():
        ufo[name].unicode = code
    ufo.features.text = kern_source(cmap)
    return ufo


def export(directory):
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise SystemExit(f"Choose an empty directory to protect existing edits: {directory}")
    doc = designspace(regular())
    # Preserve the app font's STAT labels and style links in the designspace.
    for axis in doc.axes:
        labels = WEIGHTS if axis.tag == "wght" else {0: "Roman", 1: "Italic"}
        axis.axisLabels = [
            AxisLabelDescriptor(name=label, userValue=value, elidable=value == axis.default,
                                linkedUserValue=axis.maximum if value == axis.default else None)
            for value, label in labels.items()
        ]
    for source in doc.sources:
        source.familyName = NAME
        source.styleName = source.name
        source.filename = f"PrimerStory-{source.name.replace(' ', '')}.ufo"
        master(source).save(directory / source.filename)
    for instance in doc.instances:
        instance.familyName = NAME
    path = directory / "PrimerStory.designspace"
    doc.write(path)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="New or empty directory for editable sources")
    print(export(parser.parse_args().directory))
