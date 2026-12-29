# Which picture did the model continue?

HOST, 2026-12-29. Synthetic artwork for development only. No reader, microphone, or child data.

## Results

The models consistently selected the bottom-right object even with three distractors. Whole sheets scored **12/12** on object category and crops **11/12**. The sole strict miss was a glowing orb in place of a tiny firefly. Counting a glow as sufficient would tie the conditions. Both conditions scored **9/9** for the larger objects. All 24 pages used a new bakery setting and a recognizable 2×2 layout. This small sample gives no reason to require a crop for object selection.

| Model | Sheet matches | Crop matches | Median seconds sheet / crop | USD per call |
| --- | ---: | ---: | ---: | ---: |
| Muse Image 2 | 4/4 | 3/4 | 11.47 / 9.68 | 0.010 |
| Flux 3 Klein | 4/4 | 4/4 | 15.81 / 16.59 | 0.014 |
| Flux 3.1 low | 4/4 | 4/4 | 12.03 / 9.79 | 0.030 |

All 24 attempts returned JPEGs. The reported total was **$0.432**. Times cover request through response on the host with up to three routes running concurrently. [Numbered scores, timings and digests](evidence/panel-memory.csv) map back to the local blinded grids. Below, each triplet shows the target, then the new top-left panel with the whole sheet, then with the crop.

![Comparisons for umbrella, boat, kite and firefly](evidence/panel-memory.jpg)

- **Muse** kept a painterly, full-bleed look. At native resolution the sheet result has an insect body and legs (18). The crop shows a bright ball (20). Both retained the light between the characters.
- **Klein** often left white margins. In multiple third panels it drew the hedgehog inside the oven, including one surrounded by visible flames (17). Reject these scenes in review.
- **Flux 3.1** kept the red hull but lost the striped sail with the whole sheet (7). The crop preserved both (4). All eight pages included signs or labels despite the text prohibition. A category match can hide a continuity or quality error.

## Test

Each model saw its own [high-resolution benchmark](../tooling/batch_eval/highres.py) illustration of a hedgehog in four scenes. Each scene occupied each quadrant once across four arrangements. The target was the last picture, bottom right. For each arrangement one request included the whole sheet and another included only its last frame, cropped at native resolution. Each request had exactly one JPEG reference, re-encoded at quality 95 without chroma subsampling. The odd final row of the Flux 3.1 source was omitted so all cells were equally sized.

Every request used [the same prompt](../tooling/batch_eval/panel_memory.py). It asked for the main object from the sole picture or the bottom-right picture, excluding clothing. It never named the four candidates. The new top left should show the hedgehog presenting that object to a rabbit baker. The remaining three panels should show kneading, watching the oven, and sharing bread. Conditions alternated which ran first across pairs. Each provider and model was pinned, with no fallback, 3:4, 2K JPEG output, and low quality on Flux 3.1 as in the source benchmark.

The reviewer saw pages ordered by output digest, identified only by number. For each page the reviewer recorded the object visible at top left before looking up the expected target. A match requires a recognizable object from the requested category. A glow alone does not establish an insect. Layout is scored separately by checking for four distinct pictures suitable for midpoint cuts. A copy of the source scene can score on retrieval, so check the new bakery setting separately. The reviewer could infer some conditions from style or copied scenes. These are single samples without seed control, with different source artwork across models. Interpret the within-model pairs as a diagnostic, not an accuracy forecast.

## Reproduction

Run `python3 -m unittest tooling.batch_eval.test_panel_memory` offline. With local results, `python3 -m tooling.batch_eval.panel_memory` regenerates the numbered contact sheets and key in ignored `bench/results/panel-memory/`. The opt-in `--live` mode requires a fresh output directory, the original digest-pinned synthetic sheets, an authorized budget and an environment-supplied OpenRouter key. It reserves $0.25 per attempt, with eight requests and a $2 ledger per model. An unresolved attempt stops that model. No retries. Preserve the directory and receipts after any interruption.
