"""Typeset proofs from the Android resource, optionally bundle a standalone HTML tester."""
from argparse import ArgumentParser
from base64 import b64encode
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from build import OUT, ROOT


def specimen():
    ink, paper, orange, gold = "#191619", "#FFF0CD", "#FF6429", "#FFBC26"
    sheet = Image.new("RGB", (1260, 900), paper)
    draw = ImageDraw.Draw(sheet)

    def line(text, size, y, color=ink, x=630):
        font = ImageFont.truetype(OUT, size)
        draw.text((x, y), text, font=font, anchor="ms", fill=color)

    draw.rectangle((0, 0, 1260, 284), fill=ink)
    line("Primer Story", 154, 183, paper)
    line("*", 100, 192, gold, 90)
    line("*", 100, 192, gold, 1170)
    line("ABCDEFGHIJKLMNOPQRSTUVWXYZ", 55, 387)
    line("abcdefghijklmnopqrstuvwxyz", 73, 488)
    draw.line((96, 543, 1164, 543), fill=orange, width=3)
    line("0123456789", 72, 644, x=321)
    line("*", 55, 644, orange)
    line("¡!  ¿?  &  @  #  %  £  €", 47, 636, x=938)
    draw.rectangle((0, 714, 1260, 900), fill=orange)
    line("“Just one more page…”", 86, 829)
    sheet.save(ROOT / "docs/evidence/primer-story.png")

    # Use the same font file for all samples. Include an in-between weight.
    draw.rectangle((0, 0, 1260, 900), fill=paper)
    draw.rectangle((0, 0, 1260, 170), fill=ink)
    line("Primer Story", 104, 112, paper)
    line("*", 78, 124, gold, 90)
    line("*", 78, 124, gold, 1170)
    for row, weight in enumerate((300, 400, 525, 700)):
        y = 291 + row * 140
        line(str(weight), 42, y - 10, ink, 110)
        for italic, x in enumerate((228, 744)):
            font = ImageFont.truetype(OUT, 83)
            font.set_variation_by_axes([weight, italic])
            draw.text((x, y), "Little fox", font=font, fill=ink, anchor="ls")
        if row != 3:
            draw.line((62, y + 48, 1198, y + 48), fill="#E1C79A", width=2)
    draw.rectangle((0, 774, 1260, 900), fill=orange)
    phrase = "Once upon a time"
    line(phrase, 58, 849)
    left, _, right, bottom = draw.textbbox((630, 849), phrase, font=ImageFont.truetype(OUT, 58), anchor="ms")
    draw.rounded_rectangle((left, bottom + 4, right, bottom + 7), radius=2, fill=ink)
    sheet.save(ROOT / "docs/evidence/primer-story-variable.png")


def bundle(output):
    template = Path(__file__).with_name("preview.html").read_text()
    resource = "../../android/app/src/main/res/font/primer_story.ttf"
    assert template.count(resource) == 1
    output.write_text(template.replace(resource, "data:font/ttf;base64," + b64encode(OUT.read_bytes()).decode()))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--standalone", type=Path, help="Output path for the offline HTML preview")
    args = parser.parse_args()
    specimen()
    if args.standalone:
        bundle(args.standalone)
