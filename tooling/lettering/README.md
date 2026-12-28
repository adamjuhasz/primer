# Primer Story Regular

![Primer Story type specimen](../../docs/evidence/primer-story.png)

[TrueType font](../../android/app/src/main/res/font/primer_story.ttf) · [Boot reference](../../Primer-Boot.png) · [Canvas integration](../../android/app/src/main/java/org/primer/book/StoryLabel.kt)

The fox and book artwork contains five distinct letterforms. The hand-drawn P, r, i, m and e set the proportions for the rest of this display face. The lowercase letters share the rising entrance stroke, rounded feet and large counters of the original. The asterisk borrows the star above the book.

## In the app

Use `resources.getFont(R.font.primer_story)` in Kotlin or `@font/primer_story` in layouts. Android loads the checked-in resource offline. For fixed reader labels use `StoryLabel` to measure and center the ink once in the 480 × 640 design space. The connected slider and pause pill use 30 px. The finite offline book uses 34 px for its closing label.

There is one upright weight. The 189 mapped characters include printable ASCII, selected precomposed Latin accents, curly quotes, dashes and ellipsis. Use Android fallback fonts for other scripts. The original boot art stays embedded in the boot resources.

## Editing and testing

`letters.py` contains editable paths in 1,000 units per em with y increasing upward. Multiple contours in one string use even-odd fill, so a counter can be drawn inside a bowl. Separate strings are joined. `marks.py` draws punctuation and `accents.py` positions diacritics. `build.py` merges outlines, converts the curves to TrueType quadratics and creates the OpenType kerning pairs.

These optional Python tools are independent of Gradle. Run from the repository root with Python 3.14 and a local virtual environment.

```sh
python3 -m venv .local/font-tools
source .local/font-tools/bin/activate
python -m pip install -r tooling/lettering/requirements.txt
python tooling/lettering/check.py
```

After editing, run the following commands and include the updated font and proof with the source changes.

```sh
python tooling/lettering/build.py
python tooling/lettering/check.py
python tooling/lettering/specimen.py
```

The check rebuilds into a temporary directory and compares bytes. It tests vertical metrics, glyph coverage, pair spacing at 1,000 px per em, the original boot wordmark at 92.5 px per em and the three reader label widths. The wordmark test measures overlap of the two ink masks on the original 480 × 640 canvas. It allows rasterization differences. The small-size measurements use FreeType on the host.
