# Who should tell the next page?

HOST · 29 December 2026 · English picture books for age three · Synthetic examples throughout

**Try GPT-6.1 Terra first.** It let the pictures carry a joke, kept a friend's belongings in play across 24 turns and wrote a page in a median 2.86 seconds. It cost about **$1.22 per hundred finished pages**, about six cents more per hundred than DeepSeek. In the live ten-page run, Terra finished in **36.1 seconds** and DeepSeek took **62.0 seconds**. These were sequential one-page requests. The installed reader still uses DeepSeek. See the [ten-page response trial](TEN_PAGE_WRITER.md) for the new supervised reader.

**For a fast first page, try Muse Glimmer 1.5.** It wrote fastest at the median and produced a complete first page in 5.72 seconds in the ten-page run. It also asked a question on every page of that run. **For read-aloud rhythm, listen to MiniMax M4.** Mistral 5 Flash and Gemini 3.8 Flash Flex tied for the highest panel score on the common writing trial. The extra time before a picture can start matters most when the child changes the story.

[Read Terra's 24-page story](WRITER_SAMPLE.md) · [Two blind editorial reads](WRITER_EDITORIAL.md) · [See the drawings](WRITER_ART.md) · [Compare model families](WRITER_FAMILIES.md) · [Download the numbers](evidence/writers/comparison.csv)

## What feels like a picture book?

A favorite moment from Terra has a child finding a missing snail tucked into a scarf before the bear notices it. A dinosaur dips a toe into a puddle and the rainbow wiggles. In the longer story, the mouse’s hat starts as a rocket landing pad and eventually ferries a duckling. These are small discoveries the child can make by looking. Two independent AI editorial reads picked Terra first from anonymous scripts and picture directions. The second covered eight complete long stories, the first twelve complete short portfolios. No human author, parent or child participated in scoring. The trials cannot establish human equivalence or how long a child will stay interested.

- **DeepSeek** made a hat into a rain drum, the other bears into a band and the end of the rain into silence. In the illustrated run it followed a ladybird from a tickly nose to a sneeze and a hat parade. The drawing sometimes caught the wrong instant.
- **MiniMax M4** gave us the best spoken rhythm and inventive openings, including a runaway sock looking for its match. It lost track of Dot in the picnic. **Luna** turned a pear into a picnic at two scales. It leaned on questions on 18 of 21 short pages.
- **Mistral** gave a dinosaur a pebble suitcase. The first writing trial with the editorial prompt returned to boats even in unrelated openings. Its second version turned the boat into a drum, then let Captain Snail lead a parade. **Gemini 3.8** used a furry finger as a caterpillar bridge. When asked for a dinosaur it offered a rock. **3.5 Lite** made a fun banana crown and tended to drop old ideas abruptly.
- **Muse Glimmer** made clear visual jokes and short lines. Multiple invitations to ride started to sound the same. **Ember** could settle a listener down beautifully, then spend seven pictures around one lily pad. **GLM** made the sweetest family story, with Mama demonstrating how to blow the boat gently for a snail.

The three model judges favored different qualities. Each scored voice, emotional warmth, continuity, movement, illustration, surprise and listening from 1–5, equally weighted. The [rubric](../tooling/story_eval/writer_panel.py) demands specific evidence. Claude Haiku 5.5, Gemini 3.5 Flash Lite and Kimi K3.2 Flash completed the common panel. Across the two initial rounds that gave 63 complete reviews. Pilot reviews outside this panel are included in spend. Some judges saw their own work anonymously. [Scores excluding self-reviews](evidence/writers/craft-scores.csv) are available. Judge ranges overlap widely. A tenth of a point is weak evidence.

## Time and cost per page

The same prompt, character definitions and reader checks applied to all 18 candidates. The maximum planned portfolio had **21 pages**. Maple had 11 continuations, Pip had six, and there were four fresh starts from a character alone including two for Moss. Scripted interruptions added bears, a dinosaur and a banana. Failed stories can stop early. Only complete portfolios received panel scores.

All times are seconds. The three writing columns cover accepted pages including time for a settled retry. **Fresh page** is a separate measured mean from the request for a new story beat to both a validated JPEG and a playable MP3. It includes sequential writing, then parallel drawing and narration. The 16 writers in this test each got the same three starting pictures. Gemini Lite delivered two of three. The media calls and writer timings are separate samples, so the means can cross. No device decoding, animation or playback is included.

**Writer $** divides all settled writing charges, including rejected drafts, by usable pages. **Full page $** adds $0.008 for FLUX 3 Image Klein and estimated Eleven v4 Turbo speech at $0.00004 per script character including the chosen cue. Both cost columns use the larger 21-page trial. Narration length can outweigh a large token-price difference. The smaller live sample has its own cost column in the [CSV](evidence/writers/comparison.csv). The numbers describe generated pages. Unread drafts still cost money.

| Model | Pages / 21 | Panel / 5 | Write p50 | p90 | Mean | Fresh page | Writer $ | Full page $ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Mistral 5 Flash | 21 | 4.14 | 6.49 | 9.66 | 6.96 | 13.46 | 0.000400 | 0.011348 |
| Gemini 3.8 Flash Flex | 21 | 4.14 | 29.06 | 34.13 | 21.55 | 22.02 | 0.000570 | 0.012217 |
| GPT-6.1 Terra | 21 | 4.05 | 2.86 | 4.53 | 3.02 | 8.89 | 0.001679 | 0.012232 |
| DeepSeek V4.1 Flash 1214 Exacto | 21 | 4.05 | 5.85 | 11.58 | 8.38 | 11.93 | 0.000110 | 0.011601 |
| Step 5 | 21 | 4.00 | 1.24 | 2.42 | 2.29 | 8.17 | 0.001805 | 0.013963 |
| GLM 5.3 FlashX | 21 | 3.81 | 3.63 | 4.09 | 4.26 | 8.61 | 0.000408 | 0.012715 |
| Muse Glimmer 1.5 | 21 | 3.76 | 1.11 | 1.81 | 2.06 | 8.61 | 0.000827 | 0.011214 |
| MiniMax M4 | 21 | 3.71 | 4.00 | 10.16 | 5.67 | 9.54 | 0.001838 | 0.012464 |
| GPT-6 Luna | 21 | 3.62 | 1.84 | 2.64 | 5.55 | 6.15 | 0.000163 | 0.011064 |
| Muse Ember 1.1 | 21 | 3.57 | 2.43 | 2.73 | 2.37 | 8.48 | 0.000367 | 0.012032 |
| Gemini 3.5 Flash Lite | 21 | 3.33 | 1.25 | 1.35 | 1.25 | 10.25 | 0.000572 | 0.011825 |
| Claude Haiku 5.5 | 21 | 3.19 | 2.82 | 3.48 | 3.12 | 11.20 | 0.000320 | 0.013369 |
| MiMo V2.6 Pro | 17 | — | 14.42 | 48.18 | 18.06 | 13.63 | 0.000859 | 0.012062 |
| Amazon Ergo 1.0 | 16 | — | 2.75 | 23.40 | 9.13 | 19.44 | 0.008849 | 0.021077 |
| Qwen4 35B A3B | 15 | — | 6.04 | 19.72 | 12.31 | 12.65 | 0.000376 | 0.012806 |
| Kimi K3.2 Flash | 14 | — | 2.02 | 2.34 | 2.05 | 6.74 | 0.000480 | 0.011943 |
| Tencent HY4 | 1 | — | 17.99 | 17.99 | 17.99 | — | 0.114745 | 0.125825 |
| DeepSeek V4 Pro | 0 | — | — | — | — | — | — | — |

The failures belong in the comparison. DeepSeek V4 Pro ran into HTTP 429 in both rounds and supplied only one usable page in the original round. HY4 spent its evaluation allowance on reasoning in ten of eleven responses during the common trial. Its apparent price per success reflects those losses. The application has no 4,096-token evaluation ceiling. Kimi looked fast and produced some excellent pictures, but its incomplete stories make a speed-only recommendation risky. Luna had a long outlier. Gemini 3.8 used [Flex service](https://www.openrouter.ai/docs/guides/features/service-tiers) throughout the common trial. Standard-tier latency remains unknown for a comparable run.

[All writing attempts by page](evidence/writers/craft-pages.csv) · [Lines, art directions and notes](evidence/writers/craft-stories.csv) · [Individual reviews](evidence/writers/craft-reviews.csv) · [Measured media](evidence/writers/media.csv) · [Klein review](evidence/writers/art_review.csv)

## Ten real pictures and ten real narrations

Each writer started with the same already-drawn bear, blue leaf boat and the suggestion “a tiny door.” One writer produced consecutive pages. Each plan started with the latest picture published in order as its drawing reference. Up to three pictures and two voice requests could be in flight. The writer saw the notes, page number and five recent text pages. Sarah read every page through Eleven v4 Turbo. We ran one book at a time on the Mac. This is one observation per writer. Different provider loads, token counts, narration lengths and drawing times can change the order.

**First, five and ten** measure elapsed seconds until that many consecutive pages had both media files. **Extra waits** and **total extra** come from replaying those times with the actual clip lengths. They assume the opening plays for 4.049 seconds starting at generation time, immediate taps after narration, a two-second minimum swirl including a 560 ms return and no device overhead. **Lead time** is the extra head start needed to avoid every stall in that replay. No opening generation time is charged to this window. The reader can already start the first continuation during opening generation. A fresh spoken interruption has no such lead. Full-page dollars here use these ten actual scripts and charges.

| Writer | First | Five | Ten | Extra waits | Total extra | Lead time | Full page $ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Gemini 3.5 Flash Lite | 7.46 | 14.66 | 28.69 | 1 | 1.97 | 1.97 | 0.011395 |
| Muse Ember 1.1 | 7.42 | 19.54 | 32.46 | 1 | 1.93 | 1.93 | 0.011670 |
| GPT-6 Luna | 8.76 | 22.51 | 35.84 | 1 | 3.28 | 3.28 | 0.011228 |
| GPT-6.1 Terra | 8.79 | 19.70 | 36.14 | 1 | 3.30 | 3.30 | 0.011630 |
| Muse Glimmer 1.5 | 5.72 | 15.32 | 40.23 | 1 | 0.23 | 0.23 | 0.010910 |
| MiniMax M4 | 5.94 | 29.55 | 51.81 | 2 | 0.46 | 0.46 | 0.012513 |
| DeepSeek V4.1 Flash 1214 Exacto | 14.64 | 35.45 | 62.05 | 1 | 9.15 | 9.15 | 0.011262 |
| Mistral 5 Flash | 11.92 | 35.08 | 75.52 | 1 | 6.43 | 6.43 | 0.011774 |
| Gemini 3.8 Flash Flex | 10.99 | 141.64 | 271.08 | 9 | 196.91 | 197.47 | 0.012132 |

Seven writers only had an extra wait on page one. MiniMax’s second wait was 14 ms. If the first tap occurred with two pages ready, all but Gemini 3.8 Flex finished with zero extra waits in this replay. Flex still stalled seven times. Delaying the opening until two new pages are ready would move that cost to startup. Better to overlap the opening work where possible. The real reader can start a late narration after the picture and can skip a missing clip. The replay requires both media files for each page.

[Ten-page measurements and pacing](evidence/writers/windows.csv) · [Each page, source picture index, request timings, cost, script and brief](evidence/writers/window-pages.csv)

These numbers use **one writer call per page**. They are the comparison point for generating ten structured pages in one response. The drawing and narration lanes use one request per asset throughout.

## Can a story keep growing?

Ten writers got a pear picnic with Moss and Dot. Every call saw the current memory and up to five recent pages. A rocket arrived on page 5, “underwater” on 12 and “the mouse” on 19. The model had no ending, target length or hidden outline. Eight delivered 24 consecutive pages. Kimi stopped at seven. DeepSeek timed out on page 22 during a period of network trouble. We kept its 21 completed pages and did not retry the uncertain call.

All nine writers reaching page 19 put a mouse in the picture or lines. Six named Dot, four described the green hat, and three retained the feather. **All six that named Dot had also mentioned her or a mouse in the previous five pages.** Luna still had Dot in its notes but gave the mouse a dandelion hat. The notes alone have yet to demonstrate reliable recall after a long absence. A small explicit record of recurring characters and their visual markers would be worth testing next. Local goals can still change freely.

[All 220 turns](evidence/writers/picnic-stories.csv) · [Timings](evidence/writers/picnic-pages.csv) · [Blind long read](WRITER_EDITORIAL.md#the-picnic-over-24-pages)

## Letting the writer improvise

The first round used the reader's [actual Kotlin brief](../android/illustrations/src/main/java/org/primer/illustrations/StoryPage.kt). The common comparison above added this invitation.

> Make it a book we'd want to read a hundred times. Let the picture tell us something the words leave out. What would make a three-year-old lean in for the next page?

Eight writers completed both judged rounds. Five improved, with an average of 3.66 moving to 3.79. We ran a third trial after noticing repetitive questions. It placed these four sentences just before the invitation.

> Even a tiny choice can change the game. Follow what it sets in motion. Let a game go when it's played out. Trust the child to notice without always asking a question.

| Writer | Score | Revised | Pages with a question | Revised | Boat pictures | Revised |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mistral 5 Flash | 4.14 | 4.33 | 2 | 0 | 17 | 9 |
| GPT-6.1 Terra | 4.05 | 4.05 | 10 | 2 | 3 | 2 |
| MiniMax M4 | 3.71 | 4.00 | 4 | 1 | 11 | 9 |
| DeepSeek V4.1 Flash 1214 Exacto | 4.05 | 3.81 | 7 | 2 | 5 | 8 |
| Muse Glimmer 1.5 | 3.76 | 3.57 | 10 | 8 | 14 | 11 |

Here “boat” counts illustration briefs containing that word fragment. The opening in one story already has a boat. Questions count pages with at least one question mark. These are clues for an editor. A refrain can be delightful and asking a question can be exactly the right choice.

Terra’s revised story moves a ladybug from a flower to a paw to a dinosaur’s nose. A sneeze pays off the tickle. The score held, with eight fewer question pages. Mistral’s new version earned the highest panel score of any of the three rounds. DeepSeek and Glimmer scored lower with the extra direction. Keep the note as a candidate for Terra and Mistral. Each run samples a new story and later prompts depend on it. We cannot isolate the prompt effect from chance in a single pair.

[Text patterns](evidence/writers/language.csv) · [Original stories](evidence/writers/original-stories.csv) · [Original scores](evidence/writers/original-scores.csv) · [Revised stories](evidence/writers/play-stories.csv) · [Revised scores](evidence/writers/play-scores.csv) · [Revised reviews](evidence/writers/play-reviews.csv)

## Model selection and billing

The [family table](WRITER_FAMILIES.md) gives exact model IDs, release lines, prices and available intelligence scores by effort. [Artificial Analysis](https://artificialanalysis.ai/models/) places Terra above Luna across measured settings and Ember above Glimmer at the same xhigh effort. Glimmer led Ember on our read-aloud rubric. We could not verify comparable current index scores for every family. A writing trial with actual illustration briefs gives a more direct answer to the editorial question.

The OpenRouter route filter limited the catalog rates to Terra’s $1 per million uncached input tokens and $5 per million output tokens. Low effort, JSON Schema, denied data collection and supported sampling settings applied. The test removes temperature on routes that do not support it. The guard also checks the returned model, usage, and charges and stops a writer on ambiguous billing. One paid retry is permitted only after a settled unusable draft. A story can stop after a second unusable draft. The 4,096-token ceiling protects the evaluation budget only.

A linked provider can report zero router cost and charge upstream. We counted [reported cost and linked upstream inference](https://openrouter.ai/docs/cookbook/administration/usage-accounting) once each. The first pass rejected four such responses before upstream accounting was available. Separate small probes found that standard linked Gemini 3.7 and 3.8 used $1.50 / $7.50 per million, above the advertised route filter. We stopped those paths after the probes. Only Gemini 3.8 Flex and 3.5 Lite entered the common Google comparison. Gemini 3.7 has no story score.

For the comparison, Python checks provider identity and billing, and a [local Java bridge](../tooling/story_eval/WriterContract.java) gives the Android reader the content in a normalized test envelope. The reader still pins DeepSeek and rejects linked-provider usage. Terra was served through linked Azure. A deployment would need explicit route and billing support, receipt validation, failure tests and a supervised reader check. The evaluation uses synthetic prompts and prior synthetic references. No child recordings, transcripts or device files were used.

## Reproduce the measurements offline

From the repository root, run the host tests and reproduce the tables without an API key. The second command requires the project-local Android and Gradle dependencies. The last two use just the published CSV evidence plus the host evaluation dependencies.

```sh
make test-story-eval
source tooling/env.sh
bash tooling/story_eval/writers.sh --check
python3 -B -m tooling.story_eval.writer_timing docs/evidence/writers/craft-pages.csv
python3 -B -m tooling.story_eval.window_report --source docs/evidence/writers/window-pages.csv --output bench/results/window-replay
```

The timing replay uses 63 rotations of seven earlier image times and nine earlier voice times. The columns named `page_ready_s` and `ten_ready_s` in the comparison CSV are these projections. `live_attempts` counts branches, with 48 trials and 51 writer requests. `writer_trial_usd` covers the original, common and picnic writing passes only. The [ten-page measurements](evidence/writers/windows.csv) are independent of the projections.

Private raw receipts remain under ignored `bench/results`. Where they exist, run `python3 -B -m tooling.story_eval.writer_report`, `python3 -B -m tooling.story_eval.window_report` and `python3 -B -m tooling.story_eval.writer_audition` to rebuild the aggregate CSVs and local listening copy. The listening copy embeds all media, hides the names initially and needs no network connection. Its first page is the first new page after the supplied opening. The synthetic suggestion is “a tiny door.”

A new paid run requires a separate budget and empty result folders. The [writer wrapper](../tooling/story_eval/writers.sh) supports the common trial with `--craft`, the follow-up with `--play`, and the `picnic`, `media` and `window` subcommands. Network calls require `--live` and the key via private stdin. The [panel](../tooling/story_eval/writer_panel.py) evaluates complete portfolios. The [media runner](../tooling/story_eval/media_trial.py) requires explicit model selection and pinned synthetic fixtures. The original pass is retained for comparison only. Never treat the reservations for separate commands as one shared budget.

## Trial spend

[Reconciled receipts](evidence/writers/charges.csv) cover 1,484 requests including provider probes, trials and judges. The trials produced 1,021 accepted pages, 137 with real pictures and narration. Reported router and linked-provider costs were $2.543704. Estimated narration was $0.416960. The total is **$2.960664**, or **$3.340664** including $0.38 held for unresolved calls. The reserve covers four early linked responses, two 429s, a separate 404 and two timeouts. These figures exclude the separate firmware rental and earlier image-only work. No request with uncertain billing was automatically retried.
