"""Print the two-sided read-aloud and caregiver card. Requires ReportLab with Vera."""
from pathlib import Path
from math import cos, sin, pi

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "output/pdf/primer-family-guide.pdf"
FONTS = Path(reportlab.__file__).parent / "fonts"
INK, RUST, GOLD, SEA = "#202339", "#AB3909", "#F0AD18", "#00625C"
SHELL, PAPER, DIM = "#FA591E", "#FFEFCD", "#505470"


def text(c, x, y, s, size, family="Body", color=INK, width=520, center=False):
    measure = pdfmetrics.stringWidth(s, family, size)
    if measure > width or (x - measure/2 if center else x) < 27 or x + measure/(2 if center else 1) > 585:
        raise ValueError(f"Check line width ({measure:.1f}) for {s}")
    c.setFont(family, size)
    c.setFillColor(HexColor(color))
    (c.drawCentredString if center else c.drawString)(x, y, s)


def star(c, x, y, r, color=GOLD):
    c.setFillColor(HexColor(color))
    p = c.beginPath()
    p.moveTo(x, y+r)
    for i in range(4):
        a = (1-i)*pi/2
        b = -i*pi/2
        p.curveTo(x+r*.28*cos(a), y+r*.28*sin(a),
                  x+r*.28*cos(b), y+r*.28*sin(b), x+r*cos(b), y+r*sin(b))
    c.drawPath(p, stroke=0, fill=1)


def header(c, audience):
    star(c, 51, 747, 9)
    text(c, 68, 742, "Primer", 20, "Story")
    c.setFillColor(HexColor(SEA))
    c.setFont("Strong", 10)
    c.drawRightString(565, 744, audience)


def rule(c, y):
    c.setLineWidth(1)
    c.setStrokeColor(HexColor("#E6DDCC"))
    c.line(47, y, 565, y)


def device(c):
    # An original control diagram with the project's existing, unaltered boot screen.
    def box(x, y, w, h, r, color):
        c.setFillColor(HexColor(color))
        c.roundRect(x, y, w, h, r, fill=1, stroke=0)
    box(406, 504, 12, 49, 4, INK)
    box(200, 413, 211, 211, 22, RUST)
    box(200, 418, 211, 211, 22, SHELL)
    box(214, 433, 139, 181, 9, "#000000")
    c.drawImage(str(ROOT / "Primer-Boot.png"), 219, 437.5, width=129, height=172)
    box(368, 570, 29, 39, 12, INK)
    box(370, 572, 25, 35, 11, "#E74D0E")
    box(363, 449, 39, 83, 17, INK)
    box(365, 459, 35, 63, 10, "#361E1D")
    box(366, 463, 33, 55, 8, "#FA7424")
    for j in range(6):
        box(368, 471+j*8, 29, 2, .9, RUST)
    for x, y, end, label in ((232, 518, 164, "Picture"), (413, 530, 452, "Button"),
                              (385, 488, 452, "Wheel")):
        c.setStrokeColor(HexColor(SEA))
        c.setLineWidth(1.8)
        c.line(x, y, end, y)
        c.setFillColor(HexColor(PAPER))
        c.circle(x, y, 5.5, stroke=1, fill=1)
        text(c, 117 if x < 300 else 502, y-6, label, 20, "Story", SEA, center=True)
    for x, y, r in [(135, 584, 12), (157, 604, 5), (457, 435, 7), (486, 451, 12)]:
        star(c, x, y, r)


def child(c):
    header(c, "READ ALOUD TOGETHER")
    text(c, 306, 682, "Let’s read together", 45, "Story", center=True)
    text(c, 306, 650, "Can you find the golden star above the fox?", 16, center=True)
    device(c)
    steps = [
        ("Wake the book", "If the screen is dark, press the side button once."),
        ("Turn the page", "Ask your grown-up to tap the picture. Watch it swirl!"),
        ("Look and listen", "Can you point to something the storyteller named?"),
        ("Go back", "Roll the wheel up to go back and down to go forward."),
    ]
    for i, (label, line) in enumerate(steps):
        y = 364 - 68*i
        star(c, 57, y+7, 9)
        text(c, 80, y, label, 24, "Story", RUST)
        text(c, 80, y-25, line, 16.5, width=489)
    rule(c, 108)
    text(c, 306, 80, "Something scary, or a page that won’t turn?", 18, "Strong", SEA, center=True)
    text(c, 306, 54, "Show your grown-up. When you’re done, let the book sleep.", 15.5, center=True)
    c.showPage()


def parent(c):
    header(c, "RABBIT R1    /    FOR GROWN-UPS")
    text(c, 47, 692, "Reading with your child", 36, "Story")
    text(c, 47, 660, "Stay with your child. New pictures and speech appear without review.", 13, "Strong", RUST)
    text(c, 47, 638, "Preview saved pages first. Use the wheel to revisit them together offline.", 13.4)
    text(c, 47, 596, "Reading controls", 24, "Story", SEA)
    actions = [
        ("Wake", "Press the side button once if the screen is dark."),
        ("Browse", "Roll up to go back or down to go forward. Saved audio replays."),
        ("Continue", "Tap the picture or click once. Wait for the swirl to finish."),
        ("Branch", "Roll back to an earlier page and tap to take a new direction."),
        ("Start over", "Click three times quickly to switch between Maple and Moss."),
    ]
    for n, (label, details) in enumerate(actions):
        y = 565 - 28*n
        text(c, 47, y, label, 12.5, "Strong", SEA)
        text(c, 151, y, details, 12.5, width=414)
    rule(c, 434)
    text(c, 47, 401, "New pages can cost money", 21, "Story", RUST)
    for n, line in enumerate([
        "Primer sends story material to online services and prepares one page ahead.",
        "One tap can pay for two pages. There is no spending cap in the reader.",
        "If you see “Paused,” check Wi-Fi and prior charges before tapping again.",
    ]):
        text(c, 47, 377-19*n, line, 12.8)
    rule(c, 320)
    text(c, 47, 288, "Brightness and Android", 21, "Story", SEA)
    c.drawImage(str(ROOT / "docs/evidence/primer-slide-to-unlock.png"), 452, 148, 111, 148, mask="auto")
    for n, line in enumerate([
        "Primer starts at full brightness after a reboot.",
        "To adjust it, swipe across the picture from the far",
        "left to the right. Within eight seconds, drag the",
        "cream arrow all the way right. Anyone can do this.",
        "Use Android’s brightness slider. To return, tap the",
        "Primer fox in the app drawer. Your adjustment lasts",
        "until the next reboot.",
    ]):
        text(c, 47, 264-18*n, line, 12.9, width=385)
    rule(c, 134)
    text(c, 47, 103, "Sleep and power", 21, "Story", SEA)
    text(c, 47, 81, "Leave the book idle for 60 seconds to let it sleep. A short click can buy a page.", 12.1)
    text(c, 47, 62, "For shutdown, wait for updates and page turns to finish. Then hold the side", 12.1)
    text(c, 47, 43, "button for 10 seconds. There’s no confirmation menu.", 12.1, "Strong")
    c.showPage()


def build():
    PDF.parent.mkdir(exist_ok=True, parents=True)
    for name, path in (("Story", ROOT / "android/app/src/main/res/font/primer_story.ttf"),
                       ("Body", FONTS / "Vera.ttf"), ("Strong", FONTS / "VeraBd.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(path)))
    c = Canvas(str(PDF), pagesize=(612, 792), invariant=True, pageCompression=1)
    c.setTitle("Primer | Read together and parent controls")
    c.setAuthor("PrimerOS")
    child(c)
    parent(c)
    c.save()


if __name__ == "__main__":
    build()
