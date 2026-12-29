# Fresh openings in the supervised labs

A first book or explicit reset cycles through Maple the bear, Moss the dinosaur and Pip the bunny by story ID. The writer receives the character description and page number. It invents the setting, motivation, opening action, spoken words and continuity notes for [ten pages](TEN_PAGE_WRITER.md). The first illustration uses the new scene without a reference image. Later pages use the current branch’s recent scenes and latest available notes. A book keeps its assigned narrator. Opening an archive leaves its original pictures, speech and receipts in place.

The app checks opening scenes locally against the two original openings and up to twelve previous books. It ignores hero names, compares word overlap and rejects the familiar star and fern or bubble and meadow combinations. A new local check also compares movement phrases with the objects that follow them. It catches both teacup journeys below and allows the same hop across a puddle. The writer never receives another book’s opening. These checks catch close copies but cannot guarantee a distinct plot when the wording changes.

Each new opening adds one billed writer request before illustration and optional speech. A definitively unusable reply can use the existing single retry slot. Both attempts retain their reported prices. If both fail, the app leaves the previous book active. On the next explicit reset it can permanently skip that journal when both rejections have matching settled prices and failure records, with no saved opening or attempted drawing. The skipped journal retains its original ID and receipts. The new book uses the next ID and chooses a different narrator from the previous published book. A single reset never starts a second journal after buying two unsuccessful attempts. A pending charge, unknown price on an exhausted opening, missing rejection record or uncertain transport failure blocks this recovery. A prepared opening survives focus loss and the next explicit reset can publish it without buying it again.

Host verification uses mock transports only. From the repository root run `source tooling/env.sh`, then `cd android` and `./gradlew --offline :illustrations:testDebugUnitTest`. Tests cover older archives, fresh notes after a hero returns, a repeated opening with a different hero, exhausted attempts, missing responses, voice continuity and reference-free opening images. They provide no measurement of live model originality or device latency.

## Text-only opening trial

A separate live Exacto trial sampled three new openings per hero from the character alone. All nine captions differed from one another. Two of Maple’s three openings shared a recognizable setup even though the wording changed. These are the first and third synthetic picture descriptions, before punctuation cleanup.

> Maple the little honey brown bear cub, red scarf flapping, hops across a row of giant floating teacups toward a bouncing blue button.

> Maple, red scarf flying, hops across a saucer path between giant upside-down teacups after a blue bubble with tiny feet.

Both pictures have Maple hopping among giant teacups after a moving blue object. That combination was easy to miss with the original three-quarter word overlap check. Moss’s openings featured laundry, baking and a lemonade river. Pip’s featured a pond, a mushroom path and a cloud kitchen. Props including buttons, whisks and teacups recurred across heroes. This small sample cannot establish how often plots repeat.

## Paired continuation trial

The [text-only runner](../tooling/batch_eval/pacing.py) continued the first opening for each hero along two paths of eleven pages each. Both used the same structured page format, latest notes and up to five previous scenes. The baseline used the original reader instructions. The second version added only “Feel free to skip tiny steps and show a distinctly new event.” after “Continue from the latest page.” The opening instructions stayed identical.

For each transition we lowercased the picture descriptions and removed hero names and a short list of common words. Overlap is the number of distinct words in both adjacent captions divided by the number in either one. New words is the fraction of each caption’s distinct words absent from the preceding five captions, or all available earlier captions for the first few turns. Both columns show the mean across turns. These measures can miss repeated actions described in different words.

| Hero | Baseline overlap | Added sentence overlap | Baseline new words | Added sentence new words |
| --- | ---: | ---: | ---: | ---: |
| Maple | 50.6% | 33.0% | 26.3% | 38.1% |
| Moss | 28.4% | 43.4% | 39.4% | 35.1% |
| Pip | 37.4% | 28.8% | 31.0% | 43.2% |
| All 33 turns per version | 38.8% | 35.1% | 32.2% | 38.8% |

With the added sentence, 11 of 33 adjacent pairs shared at least 40% of their words, down from 18. The spoken lines averaged 18.8 words per page, up from 18.2. Maple moved from a button boat to a milk mustache, a cloud-shaped spot and a game with raindrops. Pip moved from a paper star to a lily pad and bubbles. Moss gained a kitten and a ladybug yet spent several pages lying on the rug. The sentence looks worth keeping as a small nudge. Only three paths were paired, and the model can still linger.

The nine openings and 66 continuations used `deepseek/deepseek-v4.1-flash-1214:exacto` with low reasoning effort. All 75 requests settled without retry. The local reservation was $3.00 in total and the reported cost was $0.0061428138. Routing varied between Baidu and Ornn. The trial used synthetic text only. It measured neither illustrations nor playback. With the private receipts in `bench/results/pacing-hero-01`, run `python3 -B -m tooling.batch_eval.pacing` for an offline report. The command without flags makes no requests. Run `python3 -B -m unittest tooling.batch_eval.test_pacing tooling.story_eval.test_router` for the fake transport and ledger checks.
