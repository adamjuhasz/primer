# Ten pages in one response

This evaluation uses ten pages per response. The [reader](R1_BOOK.md#preparing-eight-pages-at-a-time) now requests eight to match two four-picture sheets. The measured times and prices below belong to the original evaluation.

HOST · 29 December 2026 · Supervised reader · Synthetic characters and requests only

**Use Muse Ember 1.1 for the next supervised reader test.** It wrote ten pages in 5.17 seconds and the next ten in 6.03 seconds. Its upside-down dinosaur inside a bubble was fun to say out loud, the hum returned at the end, and the script made room for quiet. Both of our changes of direction showed up in the very next picture. The two model reviewers found the paper boat and duck a little abrupt. This is a small sample and nobody tested these stories with a child.

## What the writer receives

The full system message includes the exact JSON Schema. The same object goes in `response_format.json_schema.schema` with `type=json_schema` and `strict=true`. Every writer request sets `reasoning.effort=low`, `reasoning.exclude=true`, `provider.require_parameters=true` and `provider.data_collection=deny`. Provider choice remains with OpenRouter. Providers can interpret effort differently.

| Turn | Complete system message | Actual synthetic API body | Example reply |
|---|---|---|---|
| Start with Moss | [Opening](evidence/writers/single/opening-system.txt) | [Page 1](evidence/writers/single/opening-ember-request.json) | [Pages 1–10](evidence/writers/single/opening-ember-response.json) |
| Keep going | [Continuation](evidence/writers/single/continuation-system.txt) | [Page 11](evidence/writers/single/continuation-ember-request.json) | [Pages 11–20](evidence/writers/single/continuation-ember-response.json) |
| Ask for more bears | [Voice turn](evidence/writers/single/voice-system.txt) | [Fork from page 5](evidence/writers/single/voice-ember-request.json) | [First new picture and narration](evidence/writers/single/fork.csv) |

The voice trial branches from [Terra's opening](evidence/writers/single/opening-response.json) so every writer gets exactly the same five prior pages. The examples include evaluation-only price guards and a 12,000-token evaluation ceiling. The app sets neither. The synthetic request bodies omit credentials and HTTP headers.

[Read the schema](evidence/writers/single/pages.schema.json) · [Kotlin schema builder](../android/illustrations/src/main/java/org/primer/illustrations/StoryPage.kt) · [Request builder](../android/illustrations/src/main/java/org/primer/illustrations/NextScene.kt)

- The writer returns one object with exactly ten ordered pages. Every object requires its declared fields and disallows extra keys. The app checks all ten before starting any images or narration.
- Each page has one drawable `illustration`, an ordered `lines` array with `cue` and `text`, and `memory` with `story_so_far`, `remember` and `in_play`. The writer decides how many lines and words each moment needs. No line count or line length appears in the schema. The app requires speech and enforces a 2,048-character transport bound on the assembled script including tags. The observed range in the final trial was one to five entries and 3.16 to 22.75 seconds of speech per page.
- The opening user message contains only the hero and page number. Each later call adds up to five pages on that path and the latest notes. A filtered idea goes in a separate user message. Saving memory through each page lets the reader branch without showing the writer the discarded future. Small goals can disappear and return.
- The reader stores one integrity-checked script before drawing its first picture. Subsequent pages share its receipt. One logged, priced rejection can trigger a new writing attempt. Missing prices or ambiguous transport failures cannot authorize that retry. [Reader behavior and charges](R1_BOOK.md) covers the archive and stopping rules.

## Does repeating the schema help?

All 18 models got the same strict API schema. The control described the content in prose. We then appended the actual schema to the system message. Both used the same opening input and continuation rule, with one try per batch. Every continuation depended on that run's own opening. These are different samples, so the difference cannot be attributed solely to the extra schema.

| Placement | Valid openings | Valid continuations | Complete 20-page stories | Usable pages |
|---|---:|---:|---:|---:|
| API only | 11/18 | 10/11 | 10 | 210 |
| System and API | 13/18 | 10/13 | 10 | 230 |

The duplicate schema makes the contract explicit. It did not eliminate bad output. Haiku and MiMo returned eleven pages in the second run. GLM produced the favorite opening in both anonymous reviews, then two illustrations failed validation. The reader refuses the whole invalid batch.

## Time, quality and cost by writer

Both placements appear in the [complete comparison](evidence/writers/single/comparison.csv). The table below uses the **system and API** trial. Writing times are wall seconds for the entire response, including validation. The full wait precedes the first picture. A failed response still has a duration. Speech is average measured MP3 duration in seconds, distinct from synthesis time. We generated every accepted clip with Sarah on Eleven v4 Turbo. No child audio was used.

The writing and full-page columns are USD per usable page. They allocate settled charges for rejected drafts across accepted pages. Full-page estimates add $0.008 per individual Klein drawing and $0.00004 per narration character including the chosen audio cue. The comparison measured speech and writing. The reader trials below also generated the pictures. The narrator can change between stories in the app. Blank rates mean no usable pages. The [call log](evidence/writers/single/both-calls.csv) includes each rejected charge.

| Writer | Pages | Opening s | Next s | Speech s | Writing $ | Full page $ | Editorial read or failure |
|---|---:|---:|---:|---:|---:|---:|---|
| Muse Ember 1.1 | 20 | 5.17 | 6.03 | 6.44 | 0.000080 | 0.01103 | Best pace and response to ideas. A humming bubble returns. |
| Amazon Ergo 1.0 | 20 | 5.81 | 6.53 | 5.99 | 0.000622 | 0.01165 | A warm breathing stone is a friend. Two later voice tests ran out of tokens. |
| GPT-6 Luna | 20 | 10.22 | 10.03 | 7.91 | 0.000086 | 0.01223 | Lovely shelter for a shy bubble. Several similar pond pictures. |
| Kimi K3.2 Flash | 20 | 12.75 | 12.57 | 9.28 | 0.000253 | 0.01261 | A chant about hats works. The number of dewdrops changes. |
| Qwen4 35B A3B | 20 | 13.50 | 9.01 | 15.13 | 0.000142 | 0.01605 | A walking snowdrift is memorable. 696 words and an unfinished sentence are too much. |
| DeepSeek V4.1 Flash 1214 Exacto | 20 | 29.84 | 42.03 | 9.29 | 0.000031 | 0.01310 | Toes and nose rhyme, but the runaway boat circles back too often. |
| Muse Glimmer 1.5 | 20 | 30.25 | 3.00 | 5.84 | 0.000514 | 0.01114 | A friend chooses when to splash. The pictures never establish what animal Juno is. |
| Mistral 5 Flash | 20 | 39.39 | 38.48 | 12.28 | 0.000224 | 0.01456 | A blue thread becomes music. 562 words weigh down the action. |
| Gemini 3.8 Flash Flex | 20 | 42.33 | 11.41 | 5.19 | 0.000243 | 0.01083 | A purple boot makes a great callback. The middle feels episodic. |
| MiniMax M4 | 20 | 49.07 | 35.27 | 9.23 | 0.002253 | 0.01477 | A promise pays off in a belly landing. One reader's favorite complete story. Trim the second ride. |
| Gemini 3.5 Flash Lite | 10 | 3.44 | 3.26 | 4.35 | 0.000470 | 0.01052 | Lively picture cards with little plot. Page 17 failed. |
| GPT-6.1 Terra | 10 | 9.31 | 8.77 | 5.63 | 0.001554 | 0.01246 | Excellent mouse-sized leaf game. The second response hit the host accounting check. |
| GLM 5.3 FlashX | 10 | 13.58 | 17.39 | 7.66 | 0.000451 | 0.01226 | A tiny bubble reflects two friends. Pages 18 and 19 failed. |
| Claude Haiku 5.5 | 0 | 15.38 | — | — | — | — | Eleven pages. |
| MiMo V2.6 Pro | 0 | 27.24 | — | — | — | — | Eleven pages. |
| Step 5 | 0 | 7.02 | — | — | — | — | Invalid page four. |
| Tencent HY4 | 0 | 76.37 | — | — | — | — | Truncated at the evaluation ceiling. |
| DeepSeek V4 Pro | 0 | 0.51 | — | — | — | — | HTTP 429, charge unresolved. |

Two AI reviewers independently read newly randomized anonymous scripts and picture directions before model names were revealed. One rated cohesion, creativity, rhythm and illustration separately. The other gave an overall editorial rating. They disagreed over how to weigh longer stories. The choices above favor a clear change in each picture, read-aloud rhythm, and time to the next picture. The earlier [model-family rankings](WRITER_FAMILIES.md) and [one-page experiments](WRITER_COMPARISON.md) answer different questions.

Terra's linked provider reported $0.0084305 on 1,329 input and 1,354 output tokens for the continuation. This exceeds the nominal $0.008099 at $1/$5 per million. Its response was excluded by the evaluation guard before content validation. Do not count that as a writing failure. The exact fee breakdown was not retained. The same guard excluded the banana branch. The earlier API-only Terra story passed both batches. The app logs [reported router and separate linked charges](https://openrouter.ai/docs/cookbook/administration/usage-accounting) and uses no runtime price check.

[All 230 accepted pages](evidence/writers/single/both-pages.csv) · [Delivery cues](evidence/writers/single/both-lines.csv) · [Audio timings](evidence/writers/single/both-durations.csv) · [Spoken idea trial](evidence/writers/single/fork.csv)

[Anonymous editorial scores](evidence/writers/single/blind.csv) show both reviewers on a five-point scale. Scripts with only ten pages were assessed as openings. A high score on an opening cannot establish sustained quality.

## Changing the story

At the end of page five the experiment supplied one of two synthetic ideas as a separate user message. Six writers each tried both. All twelve requests contained the same schema in both places. Eight responses passed. **Ember** put a family of three bears in the first illustration and a ripe yellow banana beside Nib in the other. DeepSeek illustrated both too, taking 29.76 and 33.54 seconds. Gemini 3.8 gave us one bear and a banana-shaped leaf. Kimi introduced a rustle first. The trial measured the requested pictures in the text, with no microphone, art or speech requests. See the [actual outputs](evidence/writers/single/fork.csv).

## How long the reader waits

The Mac ran the real Kotlin writer, drawing client, speech client, billing journals, cache and publication logic with a JVM JPEG decoder. Each Pip run requested two ten-page scripts with the schema in both places, twenty separate Klein pictures and twenty Sarah clips. The first picture was drawn without a reference. Other drawings used a completed ancestor. The runner simulated a turn after each MP3 duration measured by ffprobe, including the two-second animation. It did not play sound through Android or measure the R1 display. The readers share a character and settings. Their particular adventures differ.

| Measured interval | [Terra](evidence/writers/single/pip-ten.csv) | [Ember](evidence/writers/single/pip-ember.csv) |
|---|---:|---:|
| First script request | 9.14 s | 5.70 s |
| First drawing after the script | 5.64 s | 5.73 s |
| First narration in parallel with drawing | 1.26 s | 1.39 s |
| First picture including overhead | 15.00 s | 11.67 s |
| All first ten drawings from launch | 34.31 s | 31.33 s |
| Next writing call after page five | 9.28 s | 6.88 s |
| Refill at page five, writing plus five drawings | 22.19 s | 19.25 s |
| Final five drawings from saved text at page ten | 10.70 s | 11.50 s |
| Largest wait to obtain next draft across 19 turns | 47 ms | 6 ms |
| Median simulated turn including animation | 2.015 s | 2.015 s |
| Cost for 20 pages, estimated speech included | $0.2224 | $0.2462 |
| Estimated cost per page | $0.01112 | $0.01231 |

In both runs all clips were available within five milliseconds of the simulated reveal. A delayed clip arriving more than six seconds later can still miss its first visit in Android. A reset or spoken change still has the full wait for fresh writing and its first drawing. Ember's quicker start came with longer narration. The earlier [16-page Moss control](evidence/writers/single/moss-ten.csv) used the API-only schema, ordered its second script at page six and cost about $0.1863. It also found all 15 pictures ready during the simulated transitions.

## Accounting and reproduction

The entire writer comparison, including the [earlier one-page phase](WRITER_COMPARISON.md), cost **$5.74 estimated**. Reported writing, image and related provider charges were $3.523495. Speech adds an estimated $2.21664. Reserving $0.58 for unresolved responses brings the conservative figure to **$6.33 rounded up** against $40 authorized. The independent image-sheet experiments and Linux rental have separate accounting. The comparison includes failures. No uncertain request was replayed just to complete a table.

The [first draft](evidence/writers/single/initial-calls.csv), [open rhythm](evidence/writers/single/rhythm-calls.csv) and [variation](evidence/writers/single/variable-calls.csv) runs contributed $0.106953 of text charges. The [first ten](evidence/writers/single/api-calls.csv) and [additional eight](evidence/writers/single/api2-calls.csv) API-only writers cost $0.149670. The second placement cost $0.153445. The twelve branches cost $0.092484. The two placement trials generated 440 measured clips. Auditions and raw receipts stay in ignored local storage.

From the repository root, use these offline checks. The last two require saved results.

```sh
source tooling/env.sh
make test-story-eval
bash tooling/story_eval/writers.sh ten --both --check
bash tooling/story_eval/writers.sh branch --check
bash tooling/batch_eval/reader.sh --check
python3 -B -m tooling.story_eval.ten_results
python3 -B -m tooling.story_eval.ten_listen
```

For a new authorized trial the live switches are `writers.sh ten --both --live`, `writers.sh branch --live`, `python3 -B -m tooling.story_eval.ten_voice --source bench/results/writer-ten-both-01 --live` and `reader.sh --live` in their respective paths. These require a private key pipe and fresh output directories. The text trials reserve up to $3.60 and $1.20 respectively and the audio runner budgets up to $5.00. Synthetic replay checks alone never contact the provider.
