# R1 startup review

**REAL_R1 · 2026-12-29 UTC · Visual acceptance failed.** The target is a single fox, book, wordmark and story sequence from power-on. The recorded restart reached the book, but showed the rabbit and R1 mark three times and a cropped launcher icon once.

This is one ordinary Android restart of the 0800 diagnostic build with the enrolled reader and an existing story. Its boot, logo, Android artwork and reader resources match the 0900 return build. The original recording and stills stay private. Timing starts at the first frame of the 45.76-second recording, already showing a logo. This is not a power-on benchmark.

## What the camera saw

| Time in recording | Visible result |
| --- | --- |
| 0.00–1.32 s | Outlined rabbit, white R1 mark and orange dot. |
| 1.32–7.64 s | Dark screen for about 6.3 seconds. |
| 7.64–9.64 s | The same rabbit and R1 return. |
| 9.64–11.08 s | Another dark gap of about 1.4 seconds. |
| 11.08–22.22 s | The rabbit and R1 return a third time, lasting over 11 seconds. |
| 22.22–24.2 s | A cut to the fox. The book, Primer wordmark and star appear. |
| 24.2–38.16 s | The finished cover stays up with a small twinkling star. The screen appears to dim near 32 seconds. Filmed brightness alone cannot identify the cause. |
| 38.16–41.37 s | An oversized fox fills the screen. Its ears and star are clipped and the wordmark disappears for about 3.2 seconds. |
| 41.37–41.70 s | The smaller logo and wordmark reappear underneath a picture already opening. The picture expands over the lettering and fills the screen. |

The clip shows no separate Haretic wordmark, Android launcher, status panel or permission prompt. Repetition of the splash is not evidence of a reboot loop. There was one observed boot count increment. The video alone does not identify which component drew each occurrence.

## What the build explains

- **Early branding.** The [increment baseline](../haretic/increments/README.md) retains Haretic's splash and kernel. Decoding frame zero of the verified `logo.bin` using [the splash reader](../haretic/branding/early.py) reveals the rabbit and R1. The stock kernel configuration enables the framebuffer console and specifies `drivers/video/logo/logo_rabbit_r1_clut224.ppm`. A change to Android's movie cannot replace either of those. The installer has separate logo and boot image inputs. There is no need to change the bootloader to investigate these assets.
- **Android artwork.** The [Android animation](../haretic/increments/artwork/README.md) has a 74-frame intro, a 36-frame twinkle with a 36-frame pause, and a one-frame ending at 30 fps. The intro's final frame, both ends of the twinkle and the ending all match `Primer-Boot.png` byte for byte. The animation does not contain the giant fox. The long wait on the wordmark is a place to measure system startup, not a reason to lengthen the animation.
- **Reader handoff.** The enrolled [Home activity](../android/app/src/stockLab/java/org/primer/book/HomeActivity.kt) centers the [adaptive app icon](../android/app/src/main/res/drawable/icon.xml) at its intrinsic size while waiting for a safe reader launch. The icon uses a 1024-square source. The [reader](../android/app/src/main/java/org/primer/book/PageView.kt) uses the correct 480×640 cover. The [opening animation](../android/app/src/main/java/org/primer/book/BookOpening.kt) begins as soon as the page is available. It can already be underway as the activity becomes visible. Both APKs have identical decoded artwork. Changing the icon shown on the launcher would miss the underlying handoff problem.

## Timing on the restored system

Two subsequent boots of 0900-restored give an independent check. The times below are monotonic Android event timestamps in seconds. They use a different clock from the video. Home already existed behind the animation on both boots.

| Boot | Home launch | Boot animation done | Book activity created by system | Reader launch | Animation end to reader launch |
| --- | ---: | ---: | ---: | ---: | ---: |
| 13, previous reader | 25.087 | 28.267 | 30.217 | 31.241 | 2.974 s |
| 14, startup brightness reader | 25.047 | 28.213 | 30.162 | 31.253 | 3.040 s |

About 1.95 seconds elapsed before Android created the book activity, then about 1.0–1.1 seconds until its launch event. That interval is consistent with the prolonged icon in the clip. It does not isolate the cause of the wait. Changing which picture Home displays can remove the visual jump independently of the launch time.

## Retest criteria

1. Keep the same full-screen 480×640 cover in Home and the reader until the first decoded page is ready. Check for a jump at the activity change and make sure the opening begins visibly at the book. Preserve the locked Home task, crash budget and interactive readiness. Add no artificial wait.
2. Treat firmware and kernel branding as a separate change. Validate the package, original recovery path and unchanged power and charging artwork before any device trial. Keep the failed 012447 image quarantined.
3. Record a full cold start and a restart separately from before the first lit frame. Include a cached story and a reader recovery. Check each transition, the first full page, lock state and time to interaction. Do not use file equality or a final focus check as proof of visual continuity.
