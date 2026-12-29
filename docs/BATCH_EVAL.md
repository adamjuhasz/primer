# Image batching and narration timing

Run from the repository root with Python 3. All three commands passed locally, including offline unit tests. The image review and mock transport tests require Pillow.

```sh
python3 -B -m unittest discover -s tooling/batch_eval
python3 -B tooling/batch_eval/window.py
python3 -B tooling/batch_eval/replay.py
```

## Original reader trial

The [ten-page writer trial](TEN_PAGE_WRITER.md) supersedes the sequential writing strategy below. It keeps the same media concurrency.

Use one ordered storyteller with up to three concurrent page illustrations and two voices synthesizing separate clips in the same narrator's voice. Keep the current Klein 768 default pending a device comparison. A page becomes available when its picture and all earlier pictures are ready. It can start playing its own clip when that arrives. A missing clip cannot block the story indefinitely. Begin writing the next page alongside the opening drawing. The first five completed turns can release another five slots for refill.

The [OpenRouter batch input rules](https://www.openrouter.ai/docs/guides/features/batch-api/images-and-files) restrict inline reference pictures by account and provider. Primer sends a private JPEG and needs an early result, per-page cancellation and the ability to branch. Hosting pages at public URLs is outside this design. A multi-output request for a single prompt does not assign a different story beat to each result. All timings below use synchronous provider endpoints with concurrency in our client. No provider batch completion time was measured.

A sheet makes sense when four scene descriptions are already available. The 2K Muse sheet produced four usable crops in nine seconds. In an unfolding story the first turn would also wait for the other three descriptions. Character bleed across panel boundaries, white borders and unused paid panels are additional risks. Separate pictures let the next turn use any ready prefix, and let a new idea replace the remaining work.

The [Moss comparison](SHEET_TRIAL.md#whole-sheet-or-last-panel) includes two successive sheet generations, each with four new scenes. The [blind bakery test](PANEL_MEMORY.md) checks whether the model could pick out the bottom-right object without its name. Both are host experiments.

## Live reader trial with a five-page refill

[Sixteen-page test story](evidence/reader-moss.jpg) · [Elapsed millisecond log](evidence/reader-moss.csv) · [Host harness](../tooling/batch_eval/ReaderTrial.java)

The Mac ran the reader's Kotlin `MapleBook`, real request validators, writer, voice, journal, image client and cache. Starting with only Moss's character, it generated an opening, ten continuations and another five after the fifth tap. The harness used Java ImageIO for 480 × 640 normalization, chose Sarah, waited for each actual MP3 duration and simulated the swirl and a tap immediately after each clip. It stopped refilling after the first refill to measure exactly 16 pages. The Android UI, physical playback, microphone, device thermal conditions and actual touch latency were outside this test.

| Event | Observed seconds from start |
|---|---:|
| First picture | 13.021 |
| Tap to use draft one | 20.187 |
| Fifth draft displayed | 71.104 |
| Ten drafts completed, next five started | 72.438 |
| Five more drafts completed | 110.368 |
| Last page displayed | 193.173 |
| Final clip ended in replay | 201.613 |

**All 15 simulated taps hit the cache.** The median wait to obtain a verified file was 2 ms, ranging from 1 to 7 ms. The simulated turn lasted 2.012–2.025 seconds including the swirl. Median request times were 5.501 seconds for writing, 4.857 seconds for the picture and 1.858 seconds for narration. These times overlap. The cold opening still took 13 seconds and a shorter opening clip or slower service can expose a gap. A branch chosen by voice or in history also has to generate a new picture.

The 48 successful requests reported $0.1292311332 for text and pictures, plus $0.08460 estimated for the 16 clips. Each app receipt rounds up individually to a microdollar. All slots settled with no retries. The story lingered on a snail for eight pages. The [text-only follow-up](SEED_STORIES.md) evaluated a pacing change after this run. This timing predates that sentence, the additional opening similarity check and fixes to interrupted foreground turns.

After `source tooling/env.sh`, use `bash tooling/batch_eval/reader.sh --check` for compilation only. An explicitly authorized fresh `--live` run reads the private key on stdin and requires ffprobe. The client accepts one story in a new directory, up to 16 pictures, 16 speech calls and 32 writing attempts using the reader's normal billing journal. No unbounded loop, automatic retry on transport failure or automatic second refill. The request count does not enforce a provider dollar cap.

## Full-page detail at R1 size

[Six matched scenes](evidence/illustrations-sequence.jpg) · [Twelve size and model variants](evidence/illustrations-detail.jpg) · [All 42 observations](evidence/illustrations-20261229.csv) · [Reference](evidence/illustrations-opening.jpg)

Each of six rounds sent one new scene with the same hedgehog reference to five model and size combinations in parallel. Each cell in the grid shows one generated image at half screen width. Results are Mac HTTP times while the build cache was uploading. The illustration service received synthetic images and text only. Small samples and simultaneous traffic limit ranking precision.

| Model and tier | Actual pixels | Median s | Mean s | Slowest s | Median JPEG kB | USD each |
|---|---:|---:|---:|---:|---:|---:|
| FLUX 3 Klein 768 | 672 × 880 | 7.93 | 7.61 | 9.90 | 409 | 0.008 |
| Meta Muse Image 2 1K | 768 × 1024 | 7.95 | 8.10 | 9.85 | 449 | 0.010 |
| FLUX 3 Klein 1.5K | 1328 × 1760 | 9.81 | 9.39 | 10.53 | 1319 | 0.011 |
| FLUX 3.1 low 2K | 1732 × 2309 | 10.22 | 9.74 | 11.35 | 2059 | 0.030 |
| Meta Muse Image 2 2K | 1376 × 1840 | 10.32 | 10.62 | 14.11 | 1312 | 0.010 |

**Muse 1K is the strongest alternative for individual pages.** The scarf and red star stayed recognizable. Muse gave the frog inside its flower a clear setting and drew the duck carrying the hedgehog over the waterfall. Other results suggested flight. FLUX 3.1 gave the lantern a clear silhouette. Muse 2K added scenery, sometimes shrinking the important action at 480 × 640. Its median file was almost three times as large as Muse 1K at the same reported price. The close timing of the two fastest variants is effectively a tie here. Visual judgments come from inspecting these pages.

The earlier twelve-way trial used a single umbrella scene with small details. Klein 768 already showed a clear subject. Larger versions showed scarf stitching and richer backgrounds, with uneven gains in pose and composition. The Muse 4K request returned 1856 × 2480. Seedream clipped the boat and MiniMax made the umbrella tiny. Riverflow took 61 seconds. Resolution labels alone are unreliable guides to returned size, legibility or speed.

The twelve-way trial cost $0.301721. The six rounds added $0.414. Run `python3 -B -m tooling.batch_eval.detail`, `python3 -B -m tooling.batch_eval.sequence` and `python3 -B -m tooling.batch_eval.audit` without live flags to review local receipts. The optional paid runners require an explicit `--live`, a private OpenRouter key and the pinned synthetic reference. Never repeat an unresolved call.

## Total latency by image model

These are **offline projections** in seconds. The [reader trial above](#live-reader-trial-with-a-five-page-refill) is the measured end-to-end Kotlin run. Use `python3 -B tooling/batch_eval/latency.py` to compare the twelve single-page choices against the same recorded Pip writer and narration.

| Full page | Images sampled | Uncached turn | Ten drafts ready | Extra wait over ten taps | Full read-through |
|---|---:|---:|---:|---:|---:|
| Klein 768 | 6 | 13.81 | 58.94 | 2.00 | 89.81 |
| Klein 1K | 1 | 14.21 | 59.12 | 1.82 | 89.64 |
| Muse 1K | 6 | 14.29 | 59.21 | 1.97 | 89.78 |
| FLUX 3.1 1K | 1 | 15.39 | 60.30 | 3.00 | 90.82 |
| Klein 1.5K | 6 | 15.58 | 60.56 | 3.41 | 91.22 |
| FLUX 3.1 low 2K | 6 | 15.93 | 61.17 | 3.81 | 91.62 |
| Muse 4K | 1 | 16.20 | 61.12 | 3.82 | 91.63 |
| Muse 2K | 6 | 16.81 | 64.74 | 5.12 | 92.94 |
| MiniMax H3 Highspeed 2K | 1 | 19.83 | 69.09 | 7.44 | 95.26 |
| Seedream 5 Flash 2K | 1 | 20.19 | 70.18 | 7.81 | 95.62 |
| Klein 2K | 1 | 21.45 | 74.69 | 9.06 | 96.88 |
| Riverflow 2.7 Pro 2K | 1 | 67.31 | 258.15 | 177.89 | 265.71 |

The uncached column averages a new branch, starting when the idea reaches the writer. Each writer duration is paired with every observed image time for that model. Narration and illustration overlap after writing. A turn needs two seconds for the animation, including 560 ms to bring the picture back. No time for recognizing speech, provider retries or reading storage is included. A reset additionally creates a new opening and has no reference picture.

The next three columns replay the ten continuations after the opening appears. Draft one's plan overlaps the measured [5.319-second opening interval](evidence/illustrations-pip-opening.json). All ten plans and actual clip durations are held fixed. There are three image slots and two audio slots. Extra wait excludes the intended 20 seconds of swirls. Read-through includes every clip including the opening, all swirls and extra wait. Each of 720 permutations repeats the first four times to fill ten positions. Rows with one sample repeat a single observation ten times, so treat them as scenarios only. No new traffic, device processing or queue contention is simulated.

The first four prompts in that same trace would be ready about 18.61 seconds after the opening. Using the measured 9.134-second Muse sheet then, the first tap would take **23.55 seconds** including the return animation even if all four voices were ready. The sheet's low unit price is most useful for an already written block.

## High-resolution sheets

[Comparison grid](evidence/illustrations-sheets.jpg) · [Synthetic opening](evidence/illustrations-opening.jpg) · [Runner](../tooling/batch_eval/highres.py)

Nine simultaneous OpenRouter requests used the same reference and a new four-scene prompt. Each sheet placed the umbrella, boat, kite and firefly in that order. The runner cut at the horizontal and vertical midpoints. Each row below is one response. Times cover HTTP through body read, with crop and PNG encoding measured separately. Seven 2K models cleared 480 × 640 per cell. Six reached 768 × 1024 or larger.

| Model | Tier | Cell pixels | HTTP seconds | Crop seconds | USD |
|---|---|---:|---:|---:|---:|
| FLUX 3 Klein | 768 | 336 × 440 | 7.276 | 0.028 | 0.008 |
| Meta Muse Image 2 | 2K | 688 × 920 | 9.014 | 0.120 | 0.010 |
| FLUX 3 Klein | 2K | 888 × 1184 | 9.467 | 0.200 | 0.014 |
| FLUX 3.1 low | 2K | 866 × 1154 | 9.735 | 0.176 | 0.030 |
| Seedream 5 Flash | 2K | 768 × 1024 | 12.292 | 0.138 | 0.018 |
| MiniMax H3 Highspeed | 2K | 880 × 1184 | 14.391 | 0.207 | 0.0480594 |
| Qwen Image 2.1 Turbo | 2K | 768 × 1024 | 20.056 | 0.170 | 0.0184 |
| Riverflow v2.7 Pro | 2K | 864 × 1152 | 67.080 | 0.185 | 0.098237 |
| FLUX 3 Klein | 4K | Rejected | 45.552 | — | 0.036 |

**Visual inspection.** The red star, yellow scarf and turquoise spines remained recognizable across all eight accepted sheets. The highest detail in the garden and pond backgrounds came from Muse. Its hedgehog held the umbrella aloft and sat inside the boat, but the firefly was faint. FLUX 3.1 made the four actions particularly clear, adding a sail to the paper boat. Its firefly was prominent. Both Klein sheets put the hedgehog beside the boat, repeating the opening pose. The 2K version had more room around the character and a finer paper texture. Seedream retained white gutters and thin panel outlines. MiniMax used brighter outlines and a more pointed muzzle. Qwen turned the firefly into a lantern. Riverflow rendered the hill and moonlight distinctly, with a longer wait. The midpoints preserved all main characters in this set. A single sheet per model cannot estimate the frequency of bad seams or character drift.

The 4K response reported a charge but failed validation before the image was saved. The receipt records a ValueError without a specific cause. The client checks image format and caps the longest edge at 4096 pixels. No retry was sent. Total reported cost was **$0.2806964**, including the rejected image, against nine $1 reservations under a $10 cap. The catalog listed no selectable high-resolution tier for Recraft. Google was skipped because the earlier Google usage failures left linked billing uncertain.

Run `python3 -B -m tooling.batch_eval.highres` to rebuild the grid from local artifacts. The optional `--live` flag requires a fresh authorized run and a private environment key. Existing output directories block repeat dispatch.

## Live synthetic four-page comparison

One OpenRouter run used a new watercolor hedgehog opening and four fixed scenes. The [local comparison](evidence/illustrations-strategies.jpg) shows the chain, shared reference and sheet crops in that order. The opening took 6.119 seconds and cost $0.008. Times below start after it was ready. The run used no child material, narration or device.

| Klein strategy | Requests | Wall seconds | Page pixels | Reported USD |
|---|---:|---:|---:|---:|
| Previous image, serial | 4 | 31.406 | 672 × 880 | 0.032 |
| Shared opening, four concurrent | 4 | 7.452 | 672 × 880 | 0.032 |
| One 2×2 sheet | 1 | 5.291 | 336 × 440 | 0.008 |

The sheet took another 0.0049 seconds to decode, split and encode four JPEGs on the Mac. Each crop has one quarter of the original pixels. The yellow scarf and red star remained visible across all three sequences. The chain kept a fuller garden background, while the shared reference reproduced the opening's smaller pond vignette in later scenes. The sheet left white gutters and carried pond artwork across the middle seam. The third panel showed a running pose but the second and third scenes were less distinct after cropping. The picture of folding a boat showed an already folded boat in all three groups. This was a single visual inspection of one sequence.

Four simultaneous Gemini 3.1 Flash Lite Image responses took 3.924–4.913 seconds individually. The client rejected their usage before accepting any image. Its billing check rejects nonfinite or negative prices and linked-provider billing. The saved errors identify the exception class only. No retry was sent. Confirmed Klein spend was **$0.080** and four unresolved calls retain **$0.800** in reservations. The 14-call limit at $0.20 each reserved at most $2.80 against the $4 allocation. Reservations are local controls, with provider prices checked after return.

Run the offline review from the repository root with `python3 -B tooling/batch_eval/review.py` using the existing ignored artifacts. The [live client](../tooling/batch_eval/live.py) requires an explicit `--live` flag and a privately supplied `OPENROUTER_API_KEY`. For an authorized fresh run use `python3 -B -m tooling.batch_eval.live opening --live`, then repeat with `chain`, `shared`, `sheet` and `gemini` in order. The client reuses verified opening receipts, refuses partial groups and keeps failed reservations. Inspect the ledger before any new run. The live experiment uses four prewritten scenes and a common opening, unlike the rolling writer and changing reference in the reader. Results here measure HTTP and local processing on the Mac.

## Live narrated window · December 29, 2026 UTC

**Partial.** The synthetic Maple opening and six drafts completed. A seventh plan arrived, but its illustration and the eighth writer request timed out. The seventh voice reservation has no completed receipt. The run ended there with no retries. No ten-draft completion time was observed.

[Story runner](../tooling/batch_eval/story.py) uses a fictional opening and the reader's notes schema, five-page history, DeepSeek V4.1 Flash 1214 Exacto, Klein and Eleven v4 Turbo with Sarah. It launches one serial writer, three ordered image futures and two independent speech workers. The first image and audio ran together. Both were ready after 5.598 seconds, with a 4.049-second clip. That point is time zero below. Each draw used the latest contiguous completed picture when its writer started.

| Draft | Reference | Written | Audio ready | Picture ready | Clip length | Simulated extra wait |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | Opening | 4.451 | 6.310 | 8.667 | 5.146 | 3.178 |
| 2 | Opening | 9.316 | 10.765 | 16.452 | 4.911 | 0.639 |
| 3 | 1 | 12.475 | 14.107 | 17.401 | 5.068 | 0 |
| 4 | 1 | 18.159 | 20.608 | 24.109 | 6.609 | 0 |
| 5 | 3 | 24.414 | 26.318 | 30.921 | 7.314 | 0 |
| 6 | 4 | 29.135 | 30.853 | 35.657 | 6.034 | 0 |

The six complete drafts were ready after about **35.66 seconds**. The [offline report](../tooling/batch_eval/story_report.py) reconstructs approximate completion times from local receipt modification times because the interrupted run never wrote its final timeline. Clip lengths are actual MP3 durations measured by ffprobe. With an explicit tap immediately after each clip and the two-second swirl below, simulated excess wait was **3.82 seconds** across six turns, all on the first two. The sixth clip would end 54.95 seconds after the opening appeared.

The seventh plan arrived at 34.08 seconds. The picture and writer timeout receipts landed at 124.184 and 124.187 seconds, consistent with the client's 90-second socket timeout. The close timing across different models suggests a possible shared interruption. The receipts establish neither a root cause nor whether the provider processed those calls. The voice receipt only records a reservation. The runner now writes UTC completion and exception timestamps for each operation.

**Distinct five-page text check.** A separate fictional opening about a golden bell produced five validated pages in one structured call between 17:06:21 and 17:06:42 UTC. It took 21.032 seconds and 3,086 completion tokens. Five serial plans in the boat story took 24.389 seconds combined. Both used the Baidu route. The five-page response arrived as a unit, while the first serial plan arrived in 4.449 seconds. Different plots and single samples limit the comparison. The separate success confirms subsequent availability only.

Confirmed image and writer charges totaled $0.0564925916 including the five-page check. Seven completed clips add $0.02228 at the app's estimated $0.00004 per character. Retained reservations total $0.34 for the uncertain image, audio and writer. Each component has a separate ceiling, with $2.20 for eleven pictures, $1.10 for eleven clips, $0.52 for writing and $0.04 for the distinct check. All fit within the extra $4 allocation.

Run `python3 -B tooling/batch_eval/story_report.py` offline against the ignored [local receipts](../bench/results/batch-story/). For an independently authorized run the live commands are `python3 -B -m tooling.batch_eval.story --live` and `python3 -B -m tooling.batch_eval.outline --live`. Each requires a privately supplied key and a fresh output directory. Existing runs refuse repeat dispatch. No recordings or device operations were involved.

## Independent ten-draft run · Pip

A new fictional opening about a bunny making music with a seed pod completed all ten drafts without retries. The same three-draw, two-voice, serial writer pipeline took **5.319 seconds** to prepare the opening. Its narration lasted 4.754 seconds. The measured [timeline](evidence/illustrations-pip.json) starts when the opening picture and clip were ready.

| Draft | Reference | Written | Audio ready | Picture ready | Clip length | Simulated display |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | Opening | 5.209 | 6.896 | 13.611 | 6.609 | 14.171 |
| 2 | Opening | 11.816 | 13.389 | 18.520 | 6.687 | 22.780 |
| 3 | Opening | 19.471 | 20.967 | 25.989 | 4.598 | 31.467 |
| 4 | 2 | 23.821 | 25.361 | 31.948 | 5.486 | 38.065 |
| 5 | 2 | 30.244 | 31.855 | 37.627 | 5.721 | 45.550 |
| 6 | 3 | 34.812 | 36.645 | 43.847 | 7.314 | 53.271 |
| 7 | 4 | 41.160 | 42.827 | 47.081 | 6.113 | 62.585 |
| 8 | 5 | 46.959 | 48.949 | 51.576 | 6.766 | 70.698 |
| 9 | 6 | 53.358 | 55.075 | 59.299 | 6.766 | 79.464 |
| 10 | 8 | 56.317 | 58.210 | 63.529 | 7.001 | 88.229 |

The first tap arrived at 4.754 seconds in the playback replay. Draft one took 13.611 seconds to draw and plan, so the first turn required **7.417 seconds beyond the two-second swirl**. All nine later turns fit the swirl. The final clip would end at **95.230 seconds**. The ten actual writer calls took 56.260 seconds in total. The last voice was ready at 58.210 seconds and the last image at **63.529 seconds**. That leaves 31.701 seconds between full readiness and the simulated end of narration. This trial measured one window and no subsequent refill.

The Pip trial added $0.0885963874 in reported costs and $0.03736 in estimated speech costs. The two narrated runs and independent five-page check together used $0.145088979 confirmed, $0.05964 estimated and $0.34 still reserved, totaling **$0.544728979** against the shared $4 allocation. Pip's separate cap was $1.65 for drawings, $1.10 for speech and $0.40 for writing. The earlier image-only comparison had its own allocation.

Replay with `python3 -B tooling/batch_eval/story_report.py --pip`. The corresponding live command is `python3 -B -m tooling.batch_eval.story --pip --live` and requires independent authorization and a fresh directory. The local folder now blocks a duplicate run.

## Narrated lookahead

[Window replay](../tooling/batch_eval/window.py) models [MapleBook](../android/illustrations/src/main/java/org/primer/illustrations/MapleBook.kt) and [TurnSwirl](../android/app/src/main/java/org/primer/book/TurnSwirl.kt). Time zero is the first published picture with its narration ready. The ten drafts are additional pages. Each row averages 1,000 paired runs of 30 explicit turns, in simulated seconds.

| Image slots | First draft | Ten ready | First extra wait | Total extra wait | Turns delayed | Through final clip |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 11.43 | 112.69 | 3.29 | 68.13 | 16.52 | 348.04 |
| 2 | 11.43 | 69.25 | 3.29 | 4.00 | 1.08 | 283.92 |
| 3 | 11.43 | 58.82 | 3.29 | 3.80 | 0.96 | 283.71 |
| 10 | 11.43 | 55.84 | 3.29 | 3.80 | 0.96 | 283.71 |

Three slots finish the first window 10.43 seconds sooner than two, saving 0.20 seconds of waiting across 30 turns. Ten slots save another 2.98 seconds on the window with identical playback timing in this sample. The first draft always needs one writer and one draw. With three slots, the first turn accounts for 3.29 of the 3.80 seconds of extra waiting.

The serial writer waits for the oldest future before starting another plan when all slots are occupied. Each finished plan starts an image and queues narration on the first available of two audio workers. Pictures publish in order. At each display with five or fewer drafts left, the worker queues enough to restore ten, starting after any prior refill. The first window is ready when all ten pictures and clips have completed.

Each tap occurs immediately after the current clip ends. The swirl allows 1.44 seconds before decode, then 0.56 seconds for arrival. Extra wait counts time beyond those two seconds through the next narration start. The final column includes the opening and final clips. The model assumes instant local decode, storage and dispatch. Historical durations are sampled independently with replacement using seed 28, with each audio duration paired to its request latency. This ignores traffic changes, failures beyond measured writer retries and relationships between writing, drawing and narration complexity.

[Timing inputs](../tooling/batch_eval/timings.json) contain only durations. The 96 [notes pages](STORY_EVAL.md) average 4.98 seconds, including both retries from 98 local writer receipts in the December 28 run. Nine [Eleven v4 Turbo samples](evidence/spoon-voices-20261228.csv) average 1.54 seconds to download and 7.09 seconds of playback. Images use the six reference samples below. No new requests or device operations occurred.

## Starting the first writer during opening generation

The three-slot replay starts just the first draft's writer when the opening draw begins. The opening displays on schedule even if writing is still underway. Drawing, narration and the second writer begin once both the opening and first plan are ready. Later refills have no head start.

Across the same 1,000 paired runs, the lead samples the six text-only Klein durations independently. Mean first-draft availability improved from 11.43 to 8.11 seconds. All ten were ready at 55.50 seconds instead of 58.82. Mean first-turn excess wait fell from **3.29 to 1.06 seconds**, and total excess wait over 30 turns fell from 3.80 to 1.43 seconds. Delayed turns averaged 0.59 instead of 0.96.

The replay also reads the ignored Pip timeline when available. It holds request durations and clip lengths fixed and models only the initial ten drafts. The last row uses the measured opening interval of 5.319 seconds. The first plan took 5.209 seconds, so starting any earlier would leave it waiting for the picture.

| Writer lead (s) | First draft (s) | Ten ready (s) | First excess wait (s) | Final clip ends (s) |
|---:|---:|---:|---:|---:|
| 0 | 13.611 | 63.529 | 7.417 | 95.230 |
| 2 | 11.611 | 61.529 | 5.417 | 93.230 |
| 4 | 9.611 | 59.529 | 3.417 | 91.230 |
| 5.319 | 8.402 | 58.321 | 2.208 | 90.022 |

Pip still waits on the first turn because the first illustration alone took 8.402 seconds. Later turns have no added wait in all four cases. The estimates assume concurrent opening work leaves the original request latencies unchanged. No new live calls were made.

## Earlier ten-page comparison with assumed audio and crop timings

| Strategy | First pair | All pairs | Total wait | Misses | Longest wait |
|---|---:|---:|---:|---:|---:|
| Sequential | 4.85 | 61.88 | 12.18 | 7.23 | 2.63 |
| Parallel, ten slots | 6.34 | 20.00 | 0 | 0 | 0 |
| Bounded, three slots | 6.34 | 23.56 | 0 | 0 | 0 |
| 2×2 sheets | 13.07 | 20.00 | 0 | 0 | 0 |
| 2×3 sheets | 13.27 | 20.00 | 0 | 0 | 0 |
| Refill, three slots | 6.34 | 26.36 | 0 | 0 | 0 |
| Refill, 2×3 sheets | 13.27 | 26.91 | 0 | 0 | 0 |
| 2×3 sheets at four times plate duration | 25.95 | 26.41 | 0 | 0 | 0 |
| Parallel with four-second audio | 6.34 | 40.00 | 0 | 0 | 0 |
| Refill with two-second turns | 6.34 | 26.36 | 3.61 | 1.87 | 2.89 |

Each column averages 720 permutations of six paired FLUX 3 Klein HTTP durations from the December 27 [reference benchmark](pricing/PipReferenceBenchmark.md). The replay uses only seconds and old_seconds from the local reference-images requests CSV. It repeats the first four samples to reach ten pages. The historical requests shared a reference and ran under concurrent load. The six samples constrain the range of simulated delays. Reordering them adds no independent observations.

At time zero the plan and common reference are ready. Sequential uses a text-only opening and then assumes previous-page references cost the same time as the common reference. Other strategies use the common reference throughout. Workers take pages in order. A separate audio worker takes two seconds per page in order. A page requires both assets. Refill releases the next five jobs on each lane once the first five pairs are ready.

Sheets use three workers. Each takes twice the sampled plate time plus an assumed 100 ms per cell for cropping before releasing all its pages. The last sheet includes unused cells. A turn is due five seconds after the previous page appeared. A miss means a positive wait, which shifts subsequent deadlines. Longest wait averages each run’s maximum.

With these assumptions audio sets the 20-second floor. Three plate workers reach it within 3.56 seconds and avoid stalls at five-second turns. At two-second turns the refill boundary alone adds 2.76 seconds of mean wait on page six.

This offline simulation excludes planning, retries, rate limits, device processing and playback. Sheet generation, actual cropping, audio duration and generated quality remain untested. No API requests, charges or device operations occurred.

## Android decode and crop · emulator

The opt-in test ran on the guarded API 37 ARM64 disposable speech AVD, emulator-5618, at 480 × 640 and 186 dpi. Both runs passed one instrumented test each and the AVD stopped successfully after each run. The test APK had no internet permission or reader setup components. All twelve packaged JPEGs matched pinned SHA-256 digests.

| Operation | Batches | Median wall time | p95 | Maximum | Initial RSS | Sampled peak RSS | Sampled peak native heap |
|---|---:|---:|---:|---:|---:|---:|---:|
| Three parallel full pages, before recycling | 24 | 24.66 ms | 41.47 ms | 46.33 ms | 172,080 KiB | 367,472 KiB | 177,341 KiB |
| One sheet into four pages, first run | 24 | 30.93 ms | 42.87 ms | 43.19 ms | 168,824 KiB | 182,856 KiB | 41,359 KiB |
| Three parallel full pages, after recycling | 24 | 24.66 ms | 30.99 ms | 31.59 ms | 172,508 KiB | 296,204 KiB | 100,318 KiB |
| One sheet into four pages, second run | 24 | 32.93 ms | 45.28 ms | 46.92 ms | 294,544 KiB | 339,544 KiB | 115,852 KiB |

The first phase ran the production `normalize()` on three distinct pages together. The second decoded a single sheet with Android ImageDecoder at 960 × 1280, split it into four equal 480 × 640 bitmaps and JPEG-encoded each at quality 90. This experimental split scales the full sheet to the exact target aspect ratio. It does not detect or remove gutters. The test verified every output's JPEG header and dimensions outside the timed interval.

Six matched synthetic model pairs came from the local detail and high-resolution trials. Each phase ran four rounds after one warm-up of each path. Inputs were already in memory. Wall times include decoding, cropping and encoding, with p95 using nearest rank. The memory sampler read process RSS, Java heap and native allocations about every 10 ms. After the first run, the production normalizer began recycling its two software bitmaps in finally blocks. The same test APK configuration and fixtures were rebuilt and rerun. Parallel peak RSS fell by 71,268 KiB and peak native allocations fell by 77,023 KiB. Whole-process RSS high-water mark fell from 370,160 to 339,544 KiB. Java heap peaks were 79,845 and 29,340 KiB in the first run, then 82,801 and 111,965 KiB in the second, in parallel and sheet order respectively. The sheet phase followed the parallel phase in the same process, so garbage collection and earlier allocations affect the comparison. The second sheet phase started with 125,720 KiB more RSS than the first. One run per build and different phase baselines limit attribution. Sampling can miss transient peaks. These emulator results do not establish R1 latency or memory limits.

Run from the repository root with the local synthetic artifacts present. The guard requires an empty device inventory to boot and a single verified online disposable target to install, instrument or stop. Use the stop command after a failed test as well.

```sh
source tooling/env.sh
python3 -B tooling/emulator/image_decode.py stage
android/gradlew --offline -p android -PimageDecodeBench=true :illustrations:assembleDebugAndroidTest
python3 -B tooling/emulator/image_decode.py verify
SERIAL=emulator-5618 HEADLESS=yes python3 -B tooling/emulator/guard.py start
SERIAL=emulator-5618 python3 -B tooling/emulator/image_decode.py run
SERIAL=emulator-5618 python3 -B tooling/emulator/guard.py stop
```

The APK is at `android/illustrations/build/outputs/apk/androidTest/debug/illustrations-debug-androidTest.apk`. Standalone illustrations lint initially flagged two classes implemented only by the consuming app. The library now excludes those two specific names from its class lookup. Both the library and consuming voice APK passed lint, with app manifest and APK checks still enabled.
