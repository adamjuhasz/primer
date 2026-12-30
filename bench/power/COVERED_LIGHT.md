# R1 light and power measurements

**REAL_R1 · 28 December 2026 · single supervised device**

The reader uses [manual brightness](../../docs/R1_CONTROLS.md). A separate
diagnostic build measured relative light with a parked, covered camera
that returned only a uniform gray value and limited exposure metadata.
In room light the continuous meter added about 287 mW at half brightness.
Dimming the static screen saved only 111 mW.

![Light readings and whole-device power on one R1](covered-light.svg)

## Whole-device gauge estimates

Two 200-second unplugged runs used fixed window brightness, first 50%,
then 100%. Each included three static controls and two one-minute
continuous meter sessions in opposite light orders. The table uses the
last ten seconds of each 20-second phase, chosen after the run to reduce
the effect of the operator moving between lighting conditions.

| Setting | 50% screen, mW | 100% screen, mW |
| --- | ---: | ---: |
| Static screen, meter off | 708 | 819 |
| Meter on, room | 994 | 1,167 |
| Meter on, bright | 1,139 | 1,499 |
| Meter on, hand shade | 1,326 | 1,171 |

The 366 settled low readings peaked at 0.2334. The 182 bright readings
started at 0.7316. Room light and hand shade did not follow the expected
ordering. With just three seconds of settling time, low and bright readings
overlapped. The test measured relative light on one device without a
calibrated source.

Power estimates integrate current and voltage. Both charge counters had
missing or reversed readings, so the paired analyzer marks the power
comparison inconclusive. This test cannot establish battery life or the
cost of starting and stopping the meter for brief readings.

## Offline check

From the repository root, use the two private traces in the order shown.
The ten-second option overrides the default three-second exclusion.

```sh
lab=.local/increments/lightlab
python3 -B bench/power/ambient.py "$lab/ambient.csv" --settle-ms 10000
python3 -B bench/power/ambient.py "$lab/ambient-100.csv" --settle-ms 10000
python3 -B bench/power/ambient_compare.py "$lab/ambient.csv" "$lab/ambient-100.csv" --settle-ms 10000
python3 -B bench/power/ambient_windows.py "$lab/ambient.csv" "$lab/ambient-100.csv"
python3 -B -m unittest discover -s bench/power
```
