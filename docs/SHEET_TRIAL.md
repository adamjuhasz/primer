# One sheet for four Moss pages

Nine synthetic OpenRouter requests compared three 2K models on the same twelve archived Moss scenes. Each request returned one portrait sheet with four panels. The three models ran concurrently within each block. The next block started after all three finished. Every block used its preceding original 480 × 640 page as the sole reference. No generated sheet or crop fed a later request in this trial.

[Pages 4–7](evidence/sheets/grid-4.jpg) · [Pages 8–11](evidence/sheets/grid-8.jpg) · [Pages 12–15](evidence/sheets/grid-12.jpg)

## Measured results

Times are seconds from the Mac. Download covers the full HTTP request through body read. Crop includes local JPEG decoding, splitting at both midpoints and encoding four JPEGs at quality 90. The two measurements exclude writer time, narration, device processing and the client's response validation and receipt writes.

| Pages | Model | Download | Crop | Cell pixels | USD |
|---|---|---:|---:|---:|---:|
| 4–7 | Muse Image 2 | 8.559 | 0.01521 | 688 × 920 | 0.010 |
| 4–7 | FLUX 3 Klein | 24.549 | 0.02776 | 888 × 1184 | 0.014 |
| 4–7 | FLUX 3.1 low | 9.283 | 0.02767 | 866 × 1154–1155 | 0.030 |
| 8–11 | Muse Image 2 | 11.936 | 0.01338 | 688 × 920 | 0.010 |
| 8–11 | FLUX 3 Klein | 13.019 | 0.02037 | 888 × 1184 | 0.014 |
| 8–11 | FLUX 3.1 low | 8.894 | 0.02425 | 866 × 1154–1155 | 0.030 |
| 12–15 | Muse Image 2 | 7.247 | 0.01268 | 688 × 920 | 0.010 |
| 12–15 | FLUX 3 Klein | 15.109 | 0.02000 | 888 × 1184 | 0.014 |
| 12–15 | FLUX 3.1 low | 9.332 | 0.02233 | 866 × 1154–1155 | 0.030 |

Muse averaged 9.26 seconds including cropping, FLUX 3.1 averaged 9.19 and Klein averaged 17.58. The three FLUX 3.1 downloads spanned 0.44 seconds. Muse cost $0.0025 per cropped page and FLUX 3.1 cost $0.0075. Total confirmed spend was **$0.162**. Nine $1 reservations fit the $9 ceiling. All settled without retries.

## Visual inspection

All 36 crops exceeded 480 × 640. Moss kept his teal body, cream belly and yellow plates. The main subjects stayed inside the cuts, though some edges showed fine panel rules or a narrow strip of adjacent artwork. The odd FLUX height gave the bottom cells one extra pixel.

- **Pages 4–7.** Muse showed the tea, leaf blanket, glowing plates and raised foot. Its spoon looked like a tipped cup. FLUX showed the spoon clearly and preserved the bedding, with less obvious glow. Klein duplicated the cup and mouse and lost the raised foot.
- **Pages 8–11.** Muse showed the snail approaching, riding on the toe and leaving a trail. FLUX captured the snail and raised toe, with less change between the last two poses. Klein repeated the old cup instead of the snail and barely changed the pose.
- **Pages 12–15.** Muse and FLUX showed the snail ride, loop, breeze and resting chin in order. Muse made the breeze more visible. Klein repeated the first pose across three panels and distorted the head in the last.

Muse gave the clearest progression for these scenes. FLUX 3.1 was close and had the narrowest measured latency range. This is one visual inspection of three sheets per model. The scenes are related and provide no estimate of general failure rates.

## Reproduction

The [runner](../tooling/batch_eval/refill_sheets.py) pins the twelve scene files and three references by SHA-256. It uses the archived scene wording verbatim under shared layout and character instructions. Other story fields, audio and receipts are excluded from requests. Local outputs stay in the ignored results folder.

Run `python3 -B -m tooling.batch_eval.refill_sheets` to rebuild the grids offline. The optional `--live` flag requires separate authorization, a privately supplied environment key and a fresh output directory. The existing directory blocks duplicate dispatch. Run `python3 -B -m unittest discover -s tooling/batch_eval` for the offline suite.

## Whole sheet or last panel?

For a background refill, send the last panel at its original resolution and name important objects in the scene description. Keep the first picture and urgent branches independent. The reader still requests one picture per page. This test evaluated a possible alternative without changing the installed reader or its provider.

[First handoff](evidence/sheets/first.jpg) · [Another matched handoff](evidence/sheets/matched.jpg) · [Second handoff in the same chain](evidence/sheets/chain.jpg) · [18 timings and sizes](evidence/sheets/results.csv) · [Blind object test](PANEL_MEMORY.md)

The [continuation runner](../tooling/batch_eval/continuity.py) sent either the prior JPEG sheet or a native-resolution crop of its bottom-right panel (JPEG quality 95, 4:4:4). Each request specified that the last page was the bottom-right or sole picture. Scenes and settings were identical within each pair. Each model used its own artwork.

1. Start both versions from the same pages 4–7 above and draw pages 8–11.
2. Repeat with the same independently drawn 8–11 sheet above for both versions and draw 12–15.
3. Draw 12–15 again using the respective outputs of step 1. Here, the two versions have different starting artwork. This shows how errors can persist into a second handoff.

| 2K model | Mean seconds per sheet, whole / crop | Seconds for eight new pages, whole / crop | USD per four pages |
|---|---:|---:|---:|
| Muse Image 2 | 9.63 / 10.52 | 20.17 / 21.35 | 0.010 |
| FLUX 3.1 low | 11.43 / 9.76 | 22.10 / 18.64 | 0.030 |
| FLUX 3 Klein | 21.59 / 22.07 | 48.40 / 37.87 | 0.014 |

Means cover three draws per version. The eight-page column sums steps 1 and 3 for a single chain, excluding the starting picture. Times include host HTTP, split and JPEG export. They exclude prompt preparation, initial reference encoding, validation, narration and the time spent waiting for the other comparisons. Six requests ran concurrently at each step. There was no consistent latency advantage. Cropping reduced total reference bytes before Base64 from 12,811,186 to 3,162,737, a **75.3% saving**. Output dimensions and charges were unchanged between versions. The 18 calls settled for $0.324.

- **Klein** brought back the mouse when Moss should have met a snail. Cropping brought the snail into the first three scenes, though the ride was missing. The mouse returned with the whole-sheet chain. The crop chain kept the snail but repeated poses.
- **Muse** gave good movement at the lowest price. It dropped the snail on the last page of the first whole-sheet result and kept it with the crop. In the next round either reference could lead to an oddly shaped head.
- **FLUX 3.1** gave the clearest silhouettes and legible movement across two handoffs. Both versions showed the snail riding the raised foot. Green tones shifted and small seams remained. In a separate [object test](PANEL_MEMORY.md), the full sheet lost the boat's sail and the crop retained it. Generated signs were also a problem there.

The distinction is between finding a panel and using it well. All 12 whole-sheet trials in the blind test selected the correct object category. Old props could still reappear in a longer scene. Excluding those distractions and reducing upload size favor a crop. Neither approach guarantees continuity or suitability for children.

### Where a sheet fits

In the [measured single-picture Moss run](BATCH_EVAL.md#live-reader-trial-with-a-five-page-refill), refill began at 72.438 seconds and tap 11 arrived at 141.889 seconds. That leaves 69.451 seconds. The recorded writing times for pages 11–14 sum to 20.538 seconds. Adding mean last-panel generation and slicing gives an estimated 31.05 seconds for Muse or 30.29 seconds for FLUX 3.1. This estimate assumes independent narration can keep up, one additional page stays separate and provider timing holds. Shorter clips and new voice branches reduce that margin. The [first-turn simulation](BATCH_EVAL.md#total-latency-by-image-model) shows why waiting to fill a sheet up front is a different tradeoff.

Run `python3 -B -m tooling.batch_eval.continuity` offline with the local receipts to verify the requests and regenerate the grids. A new paid run requires `--live`, pinned synthetic inputs, an authorized key, a fresh directory and $3.60 in reservations. Keep interrupted files for reconciliation.
