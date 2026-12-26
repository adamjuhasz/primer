# Benchmark protocol

## Host

Run `python3 bench/replay/workload.py` for a synthetic sequence of 30 starts, 100 sleep/wake pairs, 200 alternating wheel transitions, trim, kill, resume, invalid pack and burst taps. This emits a schedule only. Count actual accepted transitions separately from coalesced inputs.

`make battery-model` writes hypothetical JSON and CSV to `bench/results/`. The default 1,000 mAh × 0.8 gives 800 mAh usable. Active use consumes 62.5 mAh daily. Over the remaining 23.75 hours, 28, 8 and 2 mA yield 1.10, 3.17 and 7.27 days. The 3, 5 and 7 day idle ceilings are 8.60, 4.11 and 2.18 mA. These are workload assumptions. Use `python3 bench/power/model.py --output bench/results --capacity 850 --active-h 0.5 --sync-h 0.1 --sync-ma 100` for another scenario. Each mode has exclusive hours and total current. Charging-only sync is excluded. Zero draw returns null days. A null ceiling means no idle interval or an unattainable target.

`python3 bench/power/traces.py fixtures/traces/synthetic.txt` parses selected, redacted excerpts. Use the fixture syntax. For charge and current annotate units and polarity only after independent confirmation. Require all four power-source flags false for current. Unknown units, duplicate scalars and charging readings fail. BatteryStats estimates, wakefulness and suspend log counts remain separate observations. Percentiles use nearest rank on nonnegative millisecond samples.

The parser accepts ASCII excerpts up to 1 MiB. Use decimal values with at most 19 integer digits and 12 fractional digits. Charge and current require integral `uAh` and `uA` values. The explicit `negative=discharge` annotation is mandatory for current. Zero is a valid reading and may reflect gauge resolution. Treat every excerpt as unverified until its source, units and unplugged state are documented. Keep capture provenance and raw output private.

## Emulator

Record named AVD, API, density, build, pack, host load and trace clock. Capture accepted input, state commit, queue, decode, draw, first frame and lifecycle markers. Inspect thread counts, cache bytes and memory over repeated navigation. Record decoded bitmap allocation separately from whole-process PSS. Compare the same book and lifecycle state after settling. One memory snapshot cannot establish a trend. Check post-settle redraws, timers, alarms, jobs, wake locks and UI-thread disk, crypto or network work. Preserve warnings and failed runs. Use relative timings only. [Android benchmark guidance](https://developer.android.com/topic/performance/benchmarking/benchmarking-in-ci)

## R1 · separate authorization

Compare stock and candidate under matched brightness, ambient temperature, battery age, radio state and workload. Measure at least 12 hours idle and repeat 24–72 hour mixed runs unplugged. Log after resting, without active USB or measurement polling. Record gauge resolution, start/end values, timestamps and uncertainty. Do not infer battery current from USB. Direct instrumentation requires qualified expertise and appropriate equipment.

Use external timing for actual display response. Require 200 accepted taps with p95 ≤100 ms and p99 ≤200 ms, wheel p95 ≤100 ms, 100 confirmed deep-sleep wakes with p95 ≤750 ms and stretch 300 ms, 20 cold boots ≤30 s and crash recovery ≤3 s including repeated faults. Report actual mixed endurance against three days. A frame callback or simulated wake cannot establish these gates.
