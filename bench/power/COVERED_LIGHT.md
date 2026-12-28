# R1 light and power measurements

**REAL_R1 · 28 December 2026 · single supervised device**

With the lens parked, the camera distinguished steady bright conditions from
both room light and hand shading in these two runs. Continuous metering used
more power than the dimmer screen saved. Keep manual brightness on the reader.
A separate short-burst measurement would be needed to evaluate sampling
on wake or at intervals.

![Light readings and whole-device power on one R1](covered-light.svg)

## What the measurements mean

The [diagnostic build](../../haretic/increments/ambient/README.md) replaces
ordinary camera output with one uniform gray value and limited timing and
exposure metadata. The operator was instructed to leave a loose translucent
shield over both openings, add hand shade for DARK, remove the hand for
ROOM and use bright indirect light for BRIGHT. Physical angle, actual
illuminance and the timing of each hand movement were not instrumented.
The reported screen percentages are window settings. They do not specify
emitted light in nits.

The 50% run lasted 200 seconds and the 100% run followed on the same
discharge. Each had one warmup, three static controls with the camera off
and two sequences of three consecutive 20-second light conditions with
the camera running. The second sequence reversed the first. The camera
stream stayed open continuously for each 60-second sequence, with 80
seconds off per run. The app scheduled a gauge and light check 200 ms
after each loop. It logged 550 and 547 valid light readings, about 4.6
per active second. The camera frame rate was not measured. The 932 and
930 total rows include temperature, fuel-gauge current, voltage and numeric
light signals. All timed samples reported unplugged power. Peak recorded
battery temperature was 32.1°C. Thermal status remained zero.

The operator needed time to move between lighting conditions. The main
comparison below uses the **last ten seconds** of every light and static
phase. This choice was made after the run. It tests steady conditions only.

| Setting | 50% screen, mW | 100% screen, mW |
| --- | ---: | ---: |
| Static screen, meter off | 708 | 819 |
| Meter on, room | 994 | 1,167 |
| Meter on, bright | 1,139 | 1,499 |
| Meter on, hand shade | 1,326 | 1,171 |

- The 366 low readings peaked at 0.2334. The 182 bright readings started at
  0.7316, a 3.1× separation at the closest edges. These are consecutive
  measurements during 12 phases. They are correlated. Hand shading produced
  higher readings than room light, so the signal is unsuitable for a
  three-level light scale in this test.
- Interpolating between adjacent static phases gives estimated metering
  overhead of 287 mW in room light at half brightness. Dimming the static
  screen saved 111 mW. At half brightness with the meter running indoors,
  total draw was about 21% higher than the full-brightness static control.
  This includes the HAL, camera stack, validation and test UI. The initial
  50% hand-shade segment was unusually expensive. Even the smallest settled
  overhead of the twelve phases was 275 mW.
- The independent charge counter had missing samples and reversals. Current
  and voltage give approximate whole-device estimates. Incomplete gauge
  cross-checks, fixed run order and the small number of repetitions make
  precise savings, battery life and a break-even sample interval uncertain.

## What a five-minute interval could cost

This is a projection for a screen that stays on for five minutes indoors.
At 287 mW of steady overhead, one second of metering every 300 seconds
averages 0.96 mW, two seconds 1.91 mW and three seconds 2.87 mW. Each
extra joule spent opening and closing the camera would add 3.33 mW to
those averages. Dimming the static screen for the entire five minutes
saved an estimated 33.3 joules. Short reading sessions save less and
there is no dimming benefit while the display stays at full brightness.

The first logged signal arrived 426, 424, 442 and 426 ms after the first
sample of each camera-on sequence, in run order. These delays include
app scheduling and polling. They do not measure when the exposure became
reliable. A future trial should hold each lighting condition steady before
opening the camera and measure repeated short bursts through shutdown.
Compare against matched camera-off periods and try a two-second timeout.
Sample only with the book visible, on wake if stale and at most once per
five minutes while reading. Never wake a sleeping device to take a reading.
Close the camera immediately and keep the existing setting if uncertain.

## Timing sensitivity and reproducibility

The initial protocol discarded three seconds. Light readings overlapped in
that window. Fitting a split between phase medians at one screen setting
and scoring three-second windows at the other, then reversing settings,
gave four false bright and one missed bright across 60 windows. This
cannot distinguish movement time from camera adaptation. The data do not
establish transition latency, sunny-day reliability or the power of a
brief camera reading. Both analysis windows showed higher whole-device
draw for continuous metering than the savings from dimming.

The private traces remain in the local lab directory. Use the 50% trace
first. The CLI defaults to the initial three-second exclusion. The revised
lab display splits each measured phase into ten seconds of setup followed
by ten seconds of holding still. Use the explicit ten-second option below
to reproduce the steady comparison.

```sh
lab=.local/increments/lightlab
python3 -B bench/power/ambient.py "$lab/ambient.csv" --settle-ms 10000
python3 -B bench/power/ambient.py "$lab/ambient-100.csv" --settle-ms 10000
python3 -B bench/power/ambient_compare.py "$lab/ambient.csv" "$lab/ambient-100.csv" --settle-ms 10000
python3 -B bench/power/ambient_windows.py "$lab/ambient.csv" "$lab/ambient-100.csv"
python3 -B -m unittest discover -s bench/power
```

The single-run signal field tests a strict three-level ordering. The
paired script evaluates the two-state use case. It reports candidate
thresholds only if the selected time windows separate at both screen
settings. Those values are for analysis only. No calibration or brightness
policy was installed in Primer.
