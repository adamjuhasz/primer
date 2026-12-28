"""Typeset a proof directly from the Android resource using FreeType."""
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


if __name__ == "__main__":
    specimen()
