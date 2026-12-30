# Measuring the energy of a page turn

A faster renderer can spend more energy if it draws more frames. For the
[current paper tear](../../docs/PAGE_TURN.md), compare energy per completed
turn at actual playback speed. The reader's offscreen benchmark measures
rendering time and CPU use. Battery use for the tear remains unmeasured.

## Why frame cadence matters

**REAL_R1 · 28 December 2026 · stage 3**. One unplugged R1 compared two
versions of the two-second swirl. Both repeatedly showed the same two
predecoded pictures at manual brightness 251. Eight counterbalanced pairs
of 20-second blocks gave 80 turns per renderer. Static controls bracketed
the pairs. There was no generation, audio, decoding or user input.

| Workload | Draw calls/s | Whole-device mW | mWh per turn |
| --- | ---: | ---: | ---: |
| Static picture | One draw per block | 770.53 | — |
| Bitmap swirl | 23.68 | 877.16 | 0.4873 |
| Mesh swirl with return | 33.84 | 891.91 | 0.4955 |

The mesh drew 43% more often. Integrating current and voltage gave a 1.68%
higher energy estimate. Its mean current difference was +3.65 mA, with a
within-run paired 95% interval of +0.64 to +6.66 mA. Excluding the first
two or four seconds of each block widened the intervals across zero.
The charge counter had missing samples and reversals. This run provides
no evidence of battery savings. Draw calls count work requested by the
app and cannot establish how many frames reached the display.

## Offline check

With the original private trace, run these commands from the repository
root. The [analyzer](swirl.py) reports bitmap minus mesh and assumes
two-second turns. A different turn duration requires a new normalization.

```sh
python3 -B bench/power/swirl.py .local/increments/battery/run.csv
python3 -B -m unittest discover -s bench/power
```
