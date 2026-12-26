# Native replay and frame measurements

Run the debug instrumentation through the guarded disposable AVD harness. The test runner needs an unlocked 480 × 640 display, a validated installed 100-page demo and an active reader. Select each method separately. Instrumentation status lines begin with `Primer replay`.

## Virtual wheel

`org.primer.book.ReplayTest#verticalWheel` uses the candidate Android key mapping for app mode. An upward step at the first page stays at index 0. Ten Down pairs and ten Up pairs must produce exactly 20 accepted transitions and return to the beginning. The independent horizontal arrow replay still exercises the arrows mapping. These injected events begin at the activity and cannot establish which events a real wheel delivers through SystemUI.

## Playback

`org.primer.book.ReplayTest#playback` starts at persisted index 0 and leaves the ending at index 100. It uses a UIAutomator tap, verifies the foreground package, dispatches left and right keys, checks cancellation and multiple pointers, trims the cache and moves the activity through pause and resume. Each page transition requires exactly one accepted action, a new draw and the expected 480 × 640 bitmap or ending.

The seeded replay injects 1,089 canceled or multi-pointer gestures while advancing through the book. It then sends 1,000 randomized forward actions and one tap at the ending. All must leave the ending stable. Expected counters include 102 accepted transitions and 1,001 additional coalesced events at the ending. These synthetic actions exercise app input handling and complement separate system escape tests.

## Warm transitions

`org.primer.book.ReplayTest#warm` alternates between the current index and its neighbor for 200 accepted transitions and returns to the initial index. At the ending, the neighbor is the final illustrated page. The test spaces inputs beyond the debounce window. It checks the decoded cache cap and queue depth after each draw and requires stable draw and cache counters with an empty decode queue for one second after settling.

The `input_to_draw_us` series runs from immediately before semantic dispatch on the main thread to the timestamp recorded in the activity draw callback. The `frame_total_us` series reports Android FrameMetrics total frame durations independently. Its sample count may differ because the listener sees window frames, including unrelated draws. Dropped frame reports are recorded separately. Percentiles use nearest rank with microseconds truncated after sorting nanoseconds.

The start, midpoint and end snapshots include process PSS, managed heap usage, native heap allocation and Java thread counts. Instrumentation shares the process and contributes to these values. Three snapshots can reveal a trend but cannot establish long-term memory stability. These measurements describe relative emulator behavior. Physical touch-to-photon latency, power consumption and wake performance require hardware.
