# Page-turn prompt evaluation · 2026-12-27 UTC

The goal was a visible leap in the story on each page, with enough continuity for a toddler to recognize what changed. The previous app was 124510d. The selected writer prompt is in NextScene.kt and the selected drawing prompt is in MaplePrompt.kt.

## Live trials

OpenRouter returned usage on every request. DeepSeek V4.1 Flash 1214 via DeepInfra FP8 used low reasoning, temperature 0.9, a 768-token maximum and at most five recent scenes. FLUX 3 Image Klein used the Black Forest Labs route, portrait 3:4, 768 tier, one JPEG. Both used the app's no-fallback and data collection settings. No child data, live microphone, camera or touch input was used. The tests ran on the host using the existing authorized key, with book-only and constructed histories. No requests were made by the R1 for the evaluation.

| Stage | Calls | Usable |
| --- | ---: | ---: |
| Seven writing prompts on twelve matched histories | 84 | 76 |
| First rolling stories, up to ten turns | 114 | 110 |
| Three finalists on sixteen new histories | 48 | 46 |
| Further rolling stories, up to twelve turns | 51 | 48 |
| Three alternatives on four eight-turn runs each | 89 | 87 |
| Final comparison on six eight-turn runs each | 113 | 106 |
| Klein openings from text | 2 | 2 |
| Three drawing prompts on eight fixed scenes | 24 | 24 |
| Four six-turn image chains for each hero | 48 | 48 |
| Two final drawing prompts on six new turns for each hero | 24 | 24 |

499 writer calls cost USD 0.0620948932. 98 images cost USD 0.784. Total reported cost was USD 0.8460948932 against a USD 50 authorization. Exclusive per-call records reserved USD 0.05 for text and USD 0.10 for images before dispatch. No uncertain or duplicate requests were retried. The temporary runner was closed after the run. This evaluation limit has no effect on the app's spending policy.

## Selecting the writer

The initial candidates tested repurposing a familiar prop, helping a friend, physical play, imitation, a new job and changing the surroundings. The original prompt led that round. Later rounds combined its freedom with explicit instructions to show a consequence. Overly specific constraints could produce a series of errands, repeat the same prop or yield arbitrary setting changes.

The final comparison started at each opening, the mushroom house, the butterfly lighthouse, a sequence of flights and a drifting lily pad. Each run ended at the first unusable response. Usable means the host parser accepted the provider response, hero, format, syntax and repetition checks. No correction requests were sent. Some invalid captions began with a possessive or included a semicolon. Other responses failed before a caption was recorded. The experiment does not establish a cause for each failure.

| Final writer | Usable / attempted | Full runs | Mean seconds per attempt | First / second / third |
| --- | ---: | ---: | ---: | ---: |
| Previous A | 33 / 36 | 3 / 6 | 2.26 | 5 / 2 / 5 |
| Selected K | 48 / 48 | 6 / 6 | 2.01 | 4 / 8 / 0 |
| Event types L | 25 / 29 | 2 / 6 | 2.60 | 3 / 2 / 7 |

Two AI reviewers ranked the shuffled continuations without seeing the prompt identities. They considered progression, coherence, variety and incomplete runs. The prior version got one more first choice. K consistently placed in the top two. It asks for an action verb after the name and a payoff after travel or solving a problem. For example, Moss follows a frog's splash into a honeycomb waterfall, reaches a bee picnic, drinks from a flower cup, shrinks to bee size and rides a bumblebee taxi.

## Selecting the illustrator

The first two openings had no reference. Matched one-step trials shared a seed JPEG. In each rolling chain the variants received the same captions and their own previous generated picture. The host resized images to 480 × 640 with sips. The Android decoder uses a center crop, so the reference pixels can differ slightly. Parallel host timings include network and provider queuing. They do not predict device latency.

B leads with the action, limits the reference to character design and paper texture, and asks for a new background, pose and camera angle. In the previous chain Moss kept hugging the star during the bounce and waterfall scenes. B showed a jump followed by a slide. Both reviewers ranked the original image prompt last in both initial chain comparisons. B ranked first on both characters in the follow-up three-way chain review. The competing full-bleed collage C won 14 of 24 individual image choices in the final round. B won 10. We selected B for sustained movement across pages. The average host draw took 5.21 seconds for B and 5.45 seconds for C in those last twelve paired scenes.

The sample is small. Rankings reflect AI judgment, with a shared model family for the two writing reviewers. Content and latency vary between calls. Prompts cannot guarantee a coherent story or an accurate picture. Some frames still duplicate a character, carry an old prop forward or miss a detail. No safety certification is implied.

## Evidence

Private, ignored local artifacts under `.local/pacing/` include Page-turns.html, usage.csv, request bodies, call receipts, images, blinded comparisons, suite.log and install.log. The HTML comparison includes two matched examples and both six-turn selected sequences. The ledger includes all charged attempts and input hashes. No keys are embedded. Host checks compared both characters' selected request text to the Android source, including actual generated captions. The Kotlin tests exercise the payloads, seed isolation, image reference, five-scene window and short output contract without paid access.
