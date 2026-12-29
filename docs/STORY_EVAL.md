# An improvised book that can last for days

See the [ten-page writer](TEN_PAGE_WRITER.md) for the current supervised app, both schema placements, listening tests and pricing. The experiments below describe the earlier one-page approach.

For the later multi-model work, see [Who should tell the next page?](WRITER_COMPARISON.md) and [the two blind editorial reads](WRITER_EDITORIAL.md).

Host experiment · 2026-12-28 UTC · English, age three · Generated evaluation material only. The original host test ran without a device, image generation or speech synthesis. The [connected reader](R1_BOOK.md#narration) now uses the notes approach with Eleven v4 Turbo.

Read [Maple and the wooden spoon](STORY_SAMPLE.md) for all 24 consecutive pages of one run and its saved notes after each visit.

## Approach A

One DeepSeek call returns one page, with an illustration brief, two spoken lines, delivery cues and updated private notes. That makes the picture and the voice two views of the same event. The future reader can request both in parallel after validating the page. An audio failure should leave the picture usable.

The experiment sends the hero, opening, current page number, previous notes and up to five recent pages in chronological order. Each recent page has its picture description and both lines. The next call sees only the chosen branch. Save the notes with the page they describe, so going back to yesterday and turning a different way can never import today's discoveries. The model sees no test length, day boundary, ending or future outline.

The early versions asked for a goal and an open thread on every page. In practice the model sometimes wrote instructions for the author, such as what the next page should reveal. The later versions use three fields.

| Field | What should survive |
|---|---|
| `story_so_far` | A short account of what actually happened. |
| `remember` | Facts that could still matter, including friendships, familiar objects and the rules of a game. |
| `in_play` | What matters right now. It can change, disappear or be empty. It does not obligate the next page to continue a quest. |

A completed wish can leave a memory. A running joke can come back because something reminds the characters of it. Neither needs a countdown, a planned climax or a compulsory new problem. The model can still lose facts when it rewrites the notes. Test what it actually remembers.

## Repeat or extend the experiment

Python 3.11+ on macOS or Linux, standard library only. Run from the repository root. [Prompts](../tooling/story_eval/prompts), [test openings](../tooling/story_eval/cases.json), [output contracts](../tooling/story_eval/pages.py) and [judging rubrics](../tooling/story_eval/judge.py) are editable. Copy a prompt to a new lowercase name. A leading `@detailed`, `@living`, `@flow` or `@notes` line selects the format and is removed before inference. No marker selects the compact original format.

These commands run offline. The second prints the proposed request count and worst-case cumulative reservations.

```sh
make test-story-eval
python3 -m tooling.story_eval.run --split days --variants lap flow now --pages 24 --retry-invalid
```

A paid run needs explicit authorization, an environment-provided `OPENROUTER_API_KEY`, a new run name and an aggregate dollar ceiling. An example for three separate visits follows. Keep the same run name for every command in an experiment. Stop on any incomplete stage and inspect its receipts before proceeding.

```sh
experiment=local_trial
for n in 8 16 24
do
  python3 -m tooling.story_eval.run --live --run "$experiment" --budget 2 \
    --split days --variants lap flow now --pages "$n" --workers 4 --retry-invalid || break
done
```

After all stories complete, judge each pair in both orders. Only the first command below incurs charges. Reuse the same set and order of names for the blind packet and its separate answer key.

```sh
python3 -m tooling.story_eval.run --live --run "$experiment" --budget 2 \
  --split days --variants lap flow now --pages 24 --compare
python3 -m tooling.story_eval.report --run "$experiment" --expenses
python3 -m tooling.story_eval.report --run "$experiment" --split days --variants lap flow now --pages 24
python3 -m tooling.story_eval.report --run "$experiment" --split days --variants lap flow now --pages 24 --blind 43
python3 -m tooling.story_eval.report --run "$experiment" --split days --variants lap flow now --pages 24 --key 43
python3 -m tooling.story_eval.report --run "$experiment" --split days --variants now --pages 24 --read shade --memory
```

A live run uses OpenRouter `deepseek/deepseek-v4.1-flash-1214:exacto` without pinning the serving provider. It requests low reasoning, denies data collection and uses temperatures 0.9 for writing and 0.2 for judging. A 4,096-token output ceiling and router price ceilings are evaluation safeguards only. The reader's settings are unchanged.

[The ledger](../tooling/story_eval/router.py) reserves $0.04 under a file lock before dispatch, then substitutes the confirmed OpenRouter cost. Unpriced calls retain their reservation. A timeout stops new dispatch in that process. No uncertain request is resent. An optional retry is limited to one repeat of a priced response that failed page validation. Raw receipts include prompts, visible output, provider, latency, request fingerprint and cost under the ignored `bench/results/story/<run>/`. Reusing an ID with different inputs fails. A different run has a separate budget. Keep run files private. Use synthetic story data only.

## Interpreting the scores

The judge sees just the picture descriptions, narration and cues, with identities and private notes withheld. It scores read-aloud quality, causality, agency, payoff, pacing, picture agreement and delivery on a 1–5 scale. A preference in both orders is stronger evidence than a split. No two orderings are independent trials. Each prompt has a single stochastic trajectory per opening. The writer also served as the primary judge. Independent blinded model readings supplement that score. These are editorial signals, with no measured child preference.

The report counts repeated narration within one book after case and punctuation normalization. A silent page has no alphabetic characters in either spoken line. An overlong page has more than 28 whitespace-separated words. Earlier formats preserved soft failures, including punctuation-only pages and empty memory, for analysis. The newer `@flow` and `@notes` formats reject missing words in narration and summary and add field length constraints. A retry's latency is included in the page's request time. Timings are host HTTP measurements under variable concurrent load. They exclude queuing, local disk access, pictures and audio.

## Results

See the [aggregate scorecard](evidence/story-eval-20261228.json) for all pair decisions, costs, timings, dimensions and output checks. The following runs share receipts where inputs match.

### Prompt development

Four openings × ten pages. Two are the existing bear and dinosaur openings. The others introduce a sneezing sock and sleeping ducklings. Each prompt appeared in 64 comparisons. The baseline is a structured adaptation of the current writer's big-event instruction. The app's image-only output was never treated as spoken text.

| Prompt | What varied | Wins / ties / losses | Won both orders / 32 |
|---|---|---:|---:|
| lap | Three sentences about the listener, read-aloud pleasure and a worthwhile turn | 49 / 0 / 15 | 19 |
| heart | Detailed wish, choice, consequence and relationship | 45 / 1 / 18 | 15 |
| plain | Same as lap with an explicit preference for natural delivery | 41 / 1 / 22 | 12 |
| free | Only the audience and reading situation | 35 / 0 / 29 | 9 |
| wish | Free plus the character's immediate concern | 32 / 0 / 32 | 7 |
| thread | Detailed continuity, promises and pacing | 29 / 0 / 35 | 8 |
| echo | Refrains, clues, a returning detail and elaborate memory instructions | 21 / 1 / 42 | 3 |
| baseline | Big surprise every page | 18 / 1 / 45 | 0 |
| turn | Explicit sequence of wrong attempt, reversal and payoff | 16 / 0 / 48 | 2 |

The judge picked the first story 209 times out of 288. Both orders agreed in only 75 of 144 pairs. The broad result supports giving the writer latitude. It cannot establish the optimal number of words in a prompt. Several versions also differ in output instructions. The minimalist version could give a sock a tickle, while the big-event baseline sent that sock from a puddle to a flying sparkle boat. The more prescriptive echo repeated three pages. Even plain gave 64 of 80 lines a special delivery cue, down from lap's 79. Prompting alone did little to control overacting.

### Six unseen openings

Baseline, heart and lap each wrote six 16-page stories. These finalists were chosen before the later plain experiment. Lap and heart split their direct comparison evenly. Each won both orders twice, with two more cases sensitive to ordering. Across all comparisons lap won 18 of 24, heart 17 and baseline one. The two additional blinded reviews, one with picture descriptions and one using narration only, each preferred lap on three openings and heart on three. They agreed on four of six winners. Neither chose baseline.

A small wish helped the longer prompt on the shy visitors and the supper pear. The shorter prompt's birthday roar led to a soggy frog hug, but it also repeated a whole page. Across 96 pages lap had three repeats and two silent pages. Heart had one repeat. Three structurally invalid replies recovered on a single retry, including one with author notes embedded in a line of dialogue.

### Three visits to the same friends

Four fresh openings involve rain boots, a tune, a wooden spoon and moving shade. For each version we ran the writer to page eight, exited, reopened the receipts in a new process, continued to 16 and repeated to 24. There was no explicit day cue. This exercises restoration across sessions on a host. No time passed in the fictional world unless the writer chose it.

The first attempt at flexible memory, `living`, worked especially well when humming became a blinking game and sleeping Dot hummed back. It also produced three silent pages in the first 76. One of four runs stopped at page 20 when two consecutive illustration briefs exceeded the 500-character host limit. We kept the failure and compared all three early versions over their common 19 pages. In 8 of 12 pairings, changing which story appeared first changed the result.

For the full 24 pages, `flow` and `now` used identical formats. Flow lets a small wish be satisfied and interests change. Now explicitly asks someone to act on an immediate want. Lap still asks for a goal and a thread in its memory. The following comparison preceded the final memory-only experiment.

| Version | Won both orders / 8 | Lost both | Split | Repeated pages | Silent pages | Retried pages |
|---|---:|---:|---:|---:|---:|---:|
| lap | 5 | 0 | 3 | 1 | 2 | 3 |
| flow | 4 | 1 | 3 | 0 | 0 | 1 |
| now | 0 | 8 | 0 | 1 | 0 | 0 |

The gap between lap and flow came from a single opening. The judge split the other three direct comparisons. The independent narration-only review picked flow for boots, song and pocket, and now for shade. The reviewer with picture descriptions chose lap for boots and shade, now for song and flow for pocket. Both singled out the spoon story. They also caught weaknesses hidden by scores.

- **The spoon.** Maple shares stirring with a frog. A leaf becomes a boat and the spoon a mast. After tea and sleep, the spoon's long shadow suggests stirring sunshine. The best line was “I want to see if morning tastes the same twice.” A second boat scene partly forgets the first. The picture should make it clear that puddle soup is pretend.
- **The rain boot.** Pip's view from the boot leads to naming clouds. A teapot cloud pours pretend tea, then real rain. It feels connected even though the wish to try on the boot ended long ago. Refills and sips linger for too many pages.
- **The shade.** In lap, Moss learns that the sunbeam he was trying to block is Snail's favorite thing. He adjusts his plates. The friend's preference changes the activity. In now, the return of shade after a boat ride works, but the friends say goodnight for several pages.

The independent readings are model judgments. Original packets can be regenerated with `--blind` using the same variants in the same order. The 16-page order was `baseline heart lap` with seeds 7397 and 4781. The 19-page order was `lap living flow` with seed 5634. The 24-page order was `lap flow now` with seeds 239 and 812. Each reviewer saw only their own randomized packet.

### What to keep

Use [flow's creative prompt](../tooling/story_eval/prompts/flow.txt) as the starting point for this reader. It lets local motives change and leaves the book open. This is an editorial choice. Lap was the numerical leader, with the best example of listening to a friend's unexpected preference. Its required goal and thread fields encouraged future directions in the private state. Flow produced no silent or exactly repeated pages across its 96 pages and finished all four openings. Its loops, pronoun changes and long stretches of the same activity remain real concerns.

A separate control, [notes](../tooling/story_eval/prompts/notes.txt), kept flow's actual system message unchanged and changed only the memory schema. On 17 of 96 flow pages, at least one private note landed exactly on a schema character limit. Some broke off mid-word. Notes gives approximate word counts and checks wider bounds locally. Its 96 pages included one repeat, two recovered retries, one intentionally empty current interest and no silent pages. Its closing notes read cleanly but sometimes forgot an earlier fact. In one example, Pip's boot disappeared from the notes once he was playing with pots. A schema with no maximum cannot generate a comparable exact-limit count.

Adding this control brought the full 24-page round to 48 decisions. Lap won 19, flow 16, notes 10 and now two, with one tie. Flow beat notes in both orders for song. The remaining three head-to-head comparisons split with order. The evidence does not establish a reliable quality difference from memory formatting alone. Avoid storing a clipped note as a lasting fact. Preserve the last coherent state until a whole new page is validated. Before porting, also test recurrence over hundreds of turns, slow loops and changed character details. The current Kotlin image caption validator accepts a narrower format than these host picture descriptions.

### Narration through one key

The authenticated OpenRouter [account-filtered model list](https://openrouter.ai/docs/api/api-reference/models/list-models-filtered-by-user-provider-preferences-privacy-settings-and-guardrails) returned HTTP 200 with the same key used for the writer. It listed the dated DeepSeek model, FLUX 3 Image Klein, Eleven v4, v4 Turbo and v3. Availability and billing can change. No speech, image or physical R1 request was made by this experiment.

Use one `POST /api/v1/audio/speech` for the two lines in a single narrator's voice. After the audition below, the owner selected `elevenlabs/eleven-v4-turbo` with a random choice of `sarah`, `george` and `lily` for each seed. The [speech catalog](https://openrouter.ai/api/v1/audio/speech/models) lists 21 premade voices, MP3 and PCM, audio or event streaming, and word or character timing. [OpenRouter's ElevenLabs guide](https://openrouter.ai/blog/announcements/elevenlabs-on-openrouter/) documents expressive tags and OpenRouter-funded premade voices. Both v4 variants reject a non-default numeric speed, so use phrasing and tags. Private or cloned voices require linking an ElevenLabs key. Natural delivery and correct interpretation of particular cues still need listening tests.

The optional `--read pocket --sparing` preview passes only the first whisper, excited or sleepy cue per page. It preserves every spoken word. For flow this would send 47 tags in place of 184, leaving 49 of 96 pages untagged. Its mean input is 96.39 Unicode characters including tags. At the observed [OpenRouter rates](https://openrouter.ai/api/v1/models?output_modalities=speech), that is about $0.0077 per page for v4 or $0.0039 for v4 Turbo, excluding retries. These are estimates. No audio was synthesized and no voice quality or latency was measured.

## Audit

The run named `dec28` contains 1,136 writer requests and 396 judgments across 13 prompts and 74 story trajectories. Thirteen writer responses failed structural validation. Of the 1,123 accepted pages, eight had no spoken words under the earlier formats. Every request fingerprint was reproduced offline from the checked-in prompts, schemas and prior pages. OpenRouter reported $0.060869903 for writing and $0.039038258 for judging, $0.099908161 total against the $20 authorization. Zero unresolved charges. The scorecard's whole-run totals count each receipt once, including failed responses. The 19-page prefix and 24-page comparison overlap. Do not sum their page counts.

## Follow-up speech audition · 2026-12-28 UTC

The owner subsequently requested speech synthesis through OpenRouter. In this separate test, each of Sarah, George and Lily read [pages 13–15](STORY_SAMPLE.md) once per model. We used identical words with `[sleepily]` then `[whispering]` on 13, `[curious]` on 14 and `[excited]` on 15. All 18 requests used the existing OpenRouter key and returned ElevenLabs MP3 audio. [Measured page timings and charges](evidence/spoon-voices-20261228.csv) include the served revision and each original audio digest.

| Voice | v4 first audio | v4 complete | Turbo first audio | Turbo complete |
|---|---:|---:|---:|---:|
| Sarah | 0.92 s | 2.72 s | 0.46 s | 1.51 s |
| George | 0.95 s | 2.75 s | 0.60 s | 1.66 s |
| Lily | 1.42 s | 3.46 s | 0.42 s | 1.47 s |
| All nine pages per model | 1.10 s | 2.98 s | 0.50 s | 1.54 s |

Means are per page on the Mac from before a new HTTPS connection to receipt of the first complete MPEG audio frame and the entire response, respectively. Requests ran serially, interleaving the two models. Times exclude playback, illustration and writing. Each cell averages three different pages, too few to infer a persistent speed advantage for one voice. OpenRouter generation records confirmed $0.07608 for v4 and $0.03804 for Turbo. Private local playback copies are in `bench/results/story/spoon-voices/compare.html` with 420 ms pauses inserted between pages. Source audio and request identifiers stay out of Git.
