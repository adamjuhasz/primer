# How Primer tears off a page

The reader schedules a prepared turn for 980 ms at normal animation speed. This is the animation duration, not a measured display time. The reader lifts the bottom right, rolls the sheet up and left and tears the binding from right to left. The back shows the outgoing illustration in reverse through warm paper. Backward browsing runs the same motion in reverse. A manual request for a new drawing can first swirl the old picture. The squares return to that picture before the tear begins. [Reading controls](R1_BOOK.md) describe pausing and resuming the story.

## Keeping the top attached

[NotePage](../android/app/src/main/java/org/primer/book/NotePage.kt) describes the cross-section of a sheet with a flat attached part, a gradual bend, a tilted span and a circular roll. Distances follow the surface. The pull changes direction slightly as the corner lifts. The roll slows under tension and accelerates on release. One 20-pixel mesh cell separates the advancing tear from the moving part. This keeps an interpolated segment with one partly detached end from exposing the page behind it. The ragged edge stays in the same place on the paper throughout the turn.

This is an analytic approximation of a sheet. It has no mass-spring solver, self-collision or simulation clock. The animator supplies elapsed progress once. No integration or second easing curve is needed, even if a frame is skipped.

## Rendering

- [NotePageShader](../android/app/src/main/java/org/primer/book/NotePageShader.kt) uses [Android Graphics Shading Language](https://developer.android.com/develop/ui/views/graphics/agsl) on an accelerated Canvas from API 33. One rectangle covers the picture. For each pixel, the shader works backward along the direction of pull to find the visible sheet surface and its original ink coordinates. The edge softens over about a pixel. The visible face, reflected ink, contact shadow and highlight are computed together. A separate small path draws the torn fibers.
- [NotePageRenderer](../android/app/src/main/java/org/primer/book/NotePageRenderer.kt) uses the same pose for a 24 × 32 mesh on older releases, software canvases and after shader initialization or binding rejects the program. The fallback projects the two faces forward with reusable buffers. It can skip drawing the incoming page behind the flat, opaque region.
- [PageTransitions](../android/app/src/main/java/org/primer/book/PageTransitions.kt) retains two existing images during the turn. A completed or canceled turn drops the outgoing reference and clears both shader inputs. The reusable program stays with the view. The effect adds no idle timer, extra surface, wake lock, saved frame sequence or per-frame bitmap copy. Disabled animations skip the turn. Only a settled, still-active turn can start the next narration.

## Reader timing on stage 5

During the [supervised wheel check](HARDWARE_SESSION.md#reader-checks-on-the-r1), the reader recorded 1,002 ms from tear start to idle going back and 996 ms going forward. These two samples include Android animation scheduling. They do not measure how many frames reached the display. The local audio player started 40 ms and 33 ms after idle, respectively.

## Preparing the first turn

Constructing a shader is only part of the work. HWUI must issue a real draw before the driver can finish preparing the program. In the stage 4 offscreen benchmark, a fresh process took 166.342 ms for its first moving frame. The reader now waits until a still page is visible and narration has started loading or playing. It schedules one identical flat frame 300 ms later, using the current illustration for both shader inputs at zero progress. The frame never holds up first display or narration dispatch. It is skipped on interruption, a hidden view, a disabled animation or an earlier turn. No repeated warmup or separate rendering surface is needed.

The preparation moves that work to the still page. It still costs time and energy. A new R1 benchmark process drawing the flat frame first took 11.752 ms for the first moving frame. A second instance measured 13.926 ms. The hardware test checked the flat picture against the original gradient. Driver caches can persist between runs. These offscreen examples leave on-screen startup time unmeasured.

## Stage 4 offscreen measurement on the R1

On the stage 4 R1, HWUI rendered 480 × 640 synthetic gradients, with the display asleep and the device connected to USB. The run order was previous implementation, new mesh, shader, shader, new mesh, previous implementation. Each entry warmed up for 60 frames, then measured two passes of 60. Each path therefore had four timed passes, 240 frames. The previous implementation came from commit `54ee8d0` and kept its original easing.

| Path | Mean wall per frame | Range of pass p95 | Mean recording CPU per frame | Process CPU per 60 frames |
| --- | ---: | ---: | ---: | ---: |
| Previous | 9.027 ms | 11.174–11.862 ms | 729 µs | 477.25 ms |
| New mesh | 9.819 ms | 11.219–13.019 ms | 814 µs | 519.00 ms |
| New shader | **5.871 ms** | **7.794–8.204 ms** | **221 µs** | **203.00 ms** |

Wall time includes recording, one synchronous hardware render and mapping the result for CPU readback. The benchmark waits for each buffer. In the [final run](evidence/r1-tear-hwui.txt), zero of 240 warmed shader frames and two of 240 previous frames exceeded 16.7 ms. The shader reduced mean wall time by 35.0% and process CPU time by 57.5% relative to the previous implementation. The timing excludes cold shader compilation. A separate run captured 61 frames with two illustrated pages. The preview plays those frames at the intended speed, with brief holds at the endpoints.

These numbers do not measure presentation, dropped display frames, GPU power or battery life. The [prior swirl experiment](../bench/power/SWIRL.md) shows why frame counts and actual display cadence matter. To measure energy, use repeated unplugged, counterbalanced turns at fixed brightness with identical images and pacing, no generation or narration, and a static baseline. Compare whole-device charge per completed turn and record presented frame counts and temperature.

## Regression checks

`make test-host` runs [geometry and session tests](../android/app/src/test/java/org/primer/book/NotePageTest.kt) including partially attached segments, reversed motion, no stretching and canceled callbacks. To run the [offscreen benchmark](../android/app/src/androidTest/java/org/primer/book/NotePageBenchmark.kt) with the local SDK and one disposable reader AVD, disconnect physical devices first.

```sh
make build
make emulator SERIAL=emulator-5570 HEADLESS=yes
make bench-tear SERIAL=emulator-5570
make stop SERIAL=emulator-5570
```

The guarded target installs the debug reader and instrumentation on the selected non-kiosk AVD. It forces the new mesh, then runs the normal accelerated path and checks that the shader was selected. It checks endpoint colors, midpoint visibility, opacity and the attached top-left pixels before timing. Each report under `.local/evidence/*-tear-*.txt` has two measured passes. Emulator timings only characterize that emulator. The stage 5 boot check did not exercise this animation.
