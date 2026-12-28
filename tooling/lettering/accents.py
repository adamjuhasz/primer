"""Rounded companion marks in Primer's 1000-unit, y-up design space."""

from unicodedata import normalize


def accents(glyphs):
    """Compose Latin letters without changing the original advances or paths."""
    extra = {}
    for char in "ÀÁÂÃÄÅÇÈÉÊËÌÍÎÏÑÒÓÔÕÖÙÚÛÜÝŸŐŰŠŽØàáâãäåçèéêëìíîïñòóôõöùúûüýÿőűšžø":
        if char in "Øø":
            base, mark = ("O" if char == "Ø" else "o"), "slash"
        else:
            base, mark = normalize("NFD", char)
        width, paths = glyphs["ı" if base == "i" else base]
        x = width // 2
        y = 740 if base.isupper() else 540

        def oval(cx, cy, radius):
            r = radius
            h = round(.5523 * r)
            return (f"M{cx-r} {cy} C{cx-r} {cy+h} {cx-h} {cy+r} {cx} {cy+r} "
                    f"C{cx+h} {cy+r} {cx+r} {cy+h} {cx+r} {cy} "
                    f"C{cx+r} {cy-h} {cx+h} {cy-r} {cx} {cy-r} "
                    f"C{cx-h} {cy-r} {cx-r} {cy-h} {cx-r} {cy} Z")

        def flick(cx, sign=1):
            return (f"M{cx-53*sign} {y+44} L{cx+4*sign} {y+140} "
                    f"C{cx+36*sign} {y+191} {cx+101*sign} {y+134} {cx+60*sign} {y+94} "
                    f"L{cx-14*sign} {y+9} C{cx-36*sign} {y-13} {cx-71*sign} {y+9} {cx-53*sign} {y+44} Z")

        if mark in ("\u0300", "\u0301"):
            marks = [flick(x, -1 if mark == "\u0300" else 1)]
        elif mark == "\u030b":
            marks = [flick(x - 76), flick(x + 62)]
        elif mark == "\u0308":
            marks = [oval(x - 72, y + 71, 53), oval(x + 72, y + 71, 53)]
        elif mark == "\u030a":
            # The ring's counter must share the outer path's even-odd fill.
            marks = [oval(x, y + 88, 86) + " " + oval(x, y + 88, 35)]
        elif mark in ("\u0302", "\u030c"):
            def v(d):
                return y + (155 - d if mark == "\u030c" else d)
            marks = [f"M{x-117} {v(48)} L{x-36} {v(134)} Q{x} {v(169)} {x+36} {v(134)} "
                     f"L{x+117} {v(48)} C{x+146} {v(12)} {x+106} {v(-9)} {x+79} {v(9)} "
                     f"L{x} {v(61)} L{x-79} {v(9)} C{x-106} {v(-9)} {x-146} {v(12)} {x-117} {v(48)} Z"]
        elif mark == "\u0303":
            marks = [f"M{x-150} {y+48} C{x-81} {y+225} {x+49} {y+1} {x+105} {y+122} "
                     f"C{x+122} {y+158} {x+166} {y+143} {x+150} {y+96} "
                     f"C{x+81} {y-81} {x-49} {y+143} {x-105} {y+22} "
                     f"C{x-122} {y-14} {x-166} {y+1} {x-150} {y+48} Z"]
        elif mark == "\u0327":
            marks = [f"M{x-17} 29 L{x+54} 29 L{x+24} -37 "
                     f"C{x+156} -49 {x+101} -212 {x-63} -178 "
                     f"C{x-115} -167 {x-99} -117 {x-57} -125 "
                     f"C{x+30} -140 {x+52} -78 {x-27} -83 "
                     f"Q{x-66} -85 {x-48} -42 Z"]
        else:
            assert mark == "slash"
            d = round(width * .31)
            marks = [f"M{x-d-28} -13 L{x+d-28} {y+11} "
                     f"C{x+d-5} {y+49} {x+d+54} {y+18} {x+d+28} {y-25} "
                     f"L{x-d+28} -49 C{x-d+5} -87 {x-d-54} -56 {x-d-28} -13 Z"]
        extra[char] = width, [*paths, *marks]
    return extra
