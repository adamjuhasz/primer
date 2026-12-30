# Primer Story Variable

![Four weights of Primer Story in roman and italic](../../docs/evidence/primer-story-variable.png)

[Interactive preview](preview.html) · [TrueType font](../../android/app/src/main/res/font/primer_story.ttf) · [Alphabet](../../docs/evidence/primer-story.png) · [Boot reference](../../Primer-Boot.png) · [Canvas integration](../../android/app/src/main/java/org/primer/book/StoryLabel.kt)

The fox and book artwork contains five distinct letterforms. The hand-drawn P, r, i, m and e set the proportions for the rest of this display face. The lowercase letters share the rising entrance stroke, rounded feet and large counters of the original. The asterisk borrows the star above the book.

## In the app

Use `resources.getFont(R.font.primer_story)` in Kotlin or `@font/primer_story` in layouts. Android loads the checked-in resource offline. For fixed reader labels use `StoryLabel` to measure and center the ink in the 480 × 640 design space. The [slider](../../android/app/src/main/java/org/primer/book/ExitSlider.kt) uses 30 px at weight 475. In [PageView](../../android/app/src/main/java/org/primer/book/PageView.kt), **Paused** uses 30 px at weight 525, **Still drawing…** uses 27 px at 525 and speech captions use 27 px at 540. The [Keep going button](../../android/app/src/main/java/org/primer/book/KeepGoingView.kt) uses weight 595 and fits a 69 px title within 391 px. The finite offline book closes with a 34 px italic label at 400.

The regular upright face at 400 preserves the original lettering. The `wght` axis spans 300 through 700, including fractional weights. The app switches the `ital` axis between 0 and 1. For italic, the f descends below the line and several lowercase stems end in a curved stroke. The labels can change in place. Supply the whole style on each change and invalidate the enclosing view.

```kotlin
label.setStyle(weight = 525.5f, italic = true, underline = true)
view.invalidate()
```

Calling `label.setStyle()` restores the original appearance. Underline is a separate rounded Canvas stroke. The label positions it below the lowest visible ink and centers the combined result. The Android API controls styling programmatically. The interactive controls are in the local preview only.

The 189 mapped characters include printable ASCII, selected precomposed Latin accents, curly quotes, dashes and ellipsis. Use Android fallback fonts for other scripts. Startup and icon art remain unchanged.

## Editing and testing

`letters.py` contains editable paths in 1,000 units per em with y increasing upward. Multiple contours in one string use even-odd fill, so a counter can be drawn inside a bowl. Separate strings are joined. `marks.py` draws punctuation and `accents.py` positions diacritics. `build.py` merges outlines, converts the curves to TrueType quadratics and creates the OpenType kerning pairs. `variation.py` builds compatible masters at 300, 400 and 700 for each style. Changing the point order of a stem may require updating the corresponding italic stroke.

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
python tooling/lettering/specimen.py --standalone .local/Primer-Story.html
```

The check rebuilds into a temporary directory and compares bytes. It tests vertical metrics, glyph coverage, named instances, contour integrity, pair spacing at 1,000 px per em, the original boot wordmark at 92.5 px per em and three reference labels (slide to unlock, Paused and The end). The wordmark test measures overlap of the two ink masks on the original 480 × 640 canvas. The small-size measurements use FreeType on the host. [StoryLabelTest](../../android/app/src/androidTest/java/org/primer/book/StoryLabelTest.kt) checks actual Android rendering, style changes, width fitting and underline clearance.

Open the generated standalone HTML in a browser to edit the sample text and combine styles offline. It embeds the font. The template in this folder references the app resource by relative URL.

## Optional font editor workflow

For editing outside Python, export six UFO masters with their shared designspace. Use a new output directory each time. The [fontmake CLI](https://github.com/googlefonts/fontmake/blob/main/USAGE.md) can compile these directly.

```sh
python -m pip install -r tooling/lettering/fontmake-requirements.txt
python tooling/lettering/export.py .local/PrimerStory
fontmake -m .local/PrimerStory/PrimerStory.designspace -o variable --output-path .local/PrimerStory.ttf
```

The Python outlines remain the source of the Android build. Export is one-way. Keep any changes made in a font editor with the exported masters until they are incorporated into the Python design.
