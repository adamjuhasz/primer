"""Compatible masters for Primer Story. All coordinates are in design units."""
from copy import deepcopy
from math import hypot
import unicodedata

from fontTools.designspaceLib import DesignSpaceDocument
from fontTools.otlLib.builder import buildStatTable
from fontTools.varLib import build as compile_designspace

WEIGHTS = {300: "Light", 400: "Regular", 500: "Medium", 600: "Semibold", 700: "Bold"}


def italic_form(letter, points):
    """Redraw terminals before inclining the pen. Keep the same quadratic point order."""
    # The separate exit stroke curls back up on the last stem of i, m, n etc.
    end = {"i": 234, "ı": 234, "l": 234, "h": 545, "n": 545, "m": 841}.get(letter)
    if end:
        i = points.index((end, 122))
        curve = [(0, 122), (0, 83), (15, 75), (31, 87), (48, 99), (62, 98),
                 (62, 78), (62, 28), (4, 8), (-38, -6), (-78, -19), (-109, 2),
                 (-129, 16), (-145, 50), (-150, 96), (-150, 122)]
        assert points[(i + 16) % len(points)] == (end - 150, 122)
        for j, (x, y) in enumerate(curve):
            points[(i + j) % len(points)] = (end + x, y)
    elif letter == "f":
        # A long, soft descender replacing the flat roman foot.
        i = points.index((240, 133))
        curve = [(240, 133), (240, 28), (229, -74), (199, -143), (176, -171),
                 (158, -184), (142, -190), (112, -201), (82, -200), (57, -200),
                 (19, -200), (23, -168), (27, -143), (58, -124), (76, -90),
                 (90, -45), (90, 39)]
        assert i + len(curve) == len(points)
        points[i:] = curve
    elif letter in "adu":
        # Lift the trailing stroke of the bowl.
        end = 596 if letter == "u" else 583
        for j, (x, y) in enumerate(points):
            if x > end - 65 and y < 125:
                points[j] = (x, y + round((x - end + 65) * .6))


def normal(a, b):
    x, y = a[1] - b[1], b[0] - a[0]
    length = hypot(x, y) or 1
    return x / length, y / length


def move(points, letter, pressure, italic, principal):
    """Displace each contour along its outward normals, retaining compatible knots."""
    if italic and principal:
        italic_form(letter, points)
    # Clockwise black contours and counterclockwise holes share the same rule.
    normals = [normal(a, b) for a, b in zip(points, points[1:] + points[:1])]
    height = 500 if letter.islower() else 700
    for j, (x, y) in enumerate(points):
        ax, ay = normals[j - 1]
        bx, by = normals[j]
        # Limit the join at tight corners. Grow stems more than horizontal strokes.
        divisor = max(1.05, 1 + ax * bx + ay * by)
        nx, ny = (ax + bx) / divisor, (ay + by) / divisor
        # Keep the hairline of the A and the flared gaps in joined stems open.
        local = pressure
        if letter == "A" and pressure < 0 and x < 400:
            local *= .5
        if pressure > 0:
            if (letter in "mnhk" and y < 88) or (letter == "w" and y > 392):
                local *= .48
            elif letter == "j" and y < 0:
                local *= .7
        if pressure < 0 and y < 145:
            if (italic and letter in "adıilmnhu") or letter == "t":
                local *= .4
        ex, ey = local, local * .45
        # Keep the baseline, cap line and x-height optically stable.
        anchor = max(-1, min(1, 1 - 2 * y / height))
        px = x + nx * ex
        py = y + (ny + anchor) * ey
        if italic:
            px += (py - 240) * .2
        yield round(px), round(py)


def master(base, weight, italic):
    font = deepcopy(base)
    for code, glyph_name in font.getBestCmap().items():
        gl = font["glyf"][glyph_name]
        if not gl.numberOfContours:
            continue
        letter = unicodedata.normalize("NFD", chr(code))[0]
        width = font["hmtx"][glyph_name][0]
        pressure = {300: -27, 400: 0, 700: 24}[weight]
        if not letter.isalnum():
            pressure *= .28 if letter in "™®" else .55
        pad = (pressure if pressure > 0 else .55 * pressure) + (5 if italic else 0)
        start = 0
        for end in gl.endPtsOfContours:
            contour = list(gl.coordinates[start:end + 1])
            # Detached marks need a lighter pen, especially the ring and double dots.
            mark = min(y for x, y in contour) > (530 if letter.islower() else 727)
            scale = .28 if mark and chr(code) not in "ij" else 1
            moved = move(contour, letter, pressure * scale, italic, start == 0)
            for i, (x, y) in enumerate(moved, start):
                gl.coordinates[i] = x + round(pad), y
            start = end + 1
        gl.recalcBounds(font["glyf"])
        font["hmtx"][glyph_name] = (width + 2 * round(pad), gl.xMin)
    font["OS/2"].usWeightClass = weight
    return font


def designspace(base):
    doc = DesignSpaceDocument()
    doc.addAxisDescriptor(name="Weight", tag="wght", minimum=300, default=400, maximum=700)
    doc.addAxisDescriptor(name="Italic", tag="ital", minimum=0, default=0, maximum=1)
    for italic in (0, 1):
        for weight, style in WEIGHTS.items():
            label = style if not italic else ("Italic" if weight == 400 else style + " Italic")
            location = {"Weight": weight, "Italic": italic}
            doc.addInstanceDescriptor(styleName=label, location=location)
            if weight in (300, 400, 700):
                font = base if (weight, italic) == (400, 0) else master(base, weight, italic)
                doc.addSourceDescriptor(name=label, location=location, font=font)
    return doc


def variable(base):
    font, _, _ = compile_designspace(designspace(base))
    buildStatTable(font, [
        dict(tag="wght", name="Weight", values=[
            dict(value=w, name=s, **({"flags": 2, "linkedValue": 700} if w == 400 else {}))
            for w, s in WEIGHTS.items()]),
        dict(tag="ital", name="Italic", values=[
            dict(value=0, name="Roman", linkedValue=1, flags=2), dict(value=1, name="Italic")])
    ])
    return font
