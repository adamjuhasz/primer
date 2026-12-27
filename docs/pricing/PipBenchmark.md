# Primer · Image generation benchmark

December 27, 2026 UTC · OpenRouter · 240 verified images · 40 models · six scenes from *Pip and the Pocket Moon* · 122.1 s elapsed for successful requests.

| Group | Images | Total USD | USD per image | Mean time | Median time |
|---|---:|---:|---:|---:|---:|
| Fixed price | 120 | $2.621334 | $0.021844 | 19.88 s | 16.37 s |
| Token price | 120 | $8.366470 | $0.069721 | 17.95 s | 12.69 s |
| All models | 240 | $10.987804 | $0.045783 | 18.92 s | 13.13 s |

Combined cost includes $8.639641 through OpenRouter and $2.348163 in linked provider costs reported by the API. It excludes earlier device trials. These are API usage records, before any invoice credits or taxes.

## Price and speed findings

- Recraft V4.1 Flash was fastest at 2.29 seconds and tied Flash V2 for the lowest fixed price of $0.007 per image. Meta Muse Image 2 averaged 7.72 seconds and cost $0.01 per image.
- OpenAI GPT Image 2, 2.5 Flare and 2.5 Sunburst each averaged $0.005795 per picture at low quality. Flare was fastest of the three at 11.99 seconds. Six samples per model cannot establish long-term rankings.
- Tencent HY-World 2.1 Panorama produced 7680×3840 panoramas for $0.77 each. Its six images cost $4.62. Excluding that one model, the other 114 token-priced images cost $3.74647 and averaged 13.68 seconds. All 234 non-panorama images cost $6.36780 and averaged 16.86 seconds.

## Fixed price

Sorted by measured cost per image, with faster results first for ties.

| Model | Images | Total USD | USD per image | Mean | Median | Fastest | Slowest |
|---|---:|---:|---:|---:|---:|---:|---:|
| [recraft/recraft-v4.1-flash](https://openrouter.ai/recraft/recraft-v4.1-flash) | 6 | $0.042000 | $0.007000 | 2.29 s | 2.43 s | 1.67 s | 2.66 s |
| [recraft/recraft-v4.1-flash-v2](https://openrouter.ai/recraft/recraft-v4.1-flash-v2) | 6 | $0.042000 | $0.007000 | 2.86 s | 2.78 s | 2.58 s | 3.43 s |
| [black-forest-labs/flux-3-image-klein](https://openrouter.ai/black-forest-labs/flux-3-image-klein) | 6 | $0.048000 | $0.008000 | 4.85 s | 4.32 s | 2.74 s | 7.89 s |
| [meta/muse-image-2](https://openrouter.ai/meta/muse-image-2) | 6 | $0.060000 | $0.010000 | 7.72 s | 7.33 s | 6.32 s | 9.76 s |
| [meta/muse-image](https://openrouter.ai/meta/muse-image) | 6 | $0.060000 | $0.010000 | 19.01 s | 18.23 s | 10.49 s | 25.55 s |
| [black-forest-labs/flux-3-1-image](https://openrouter.ai/black-forest-labs/flux-3-1-image) | 6 | $0.067500 | $0.011250 | 6.64 s | 6.56 s | 6.35 s | 7.06 s |
| [krea/krea-2-medium-turbo](https://openrouter.ai/krea/krea-2-medium-turbo) | 6 | $0.090000 | $0.015000 | 22.66 s | 17.20 s | 12.14 s | 37.53 s |
| [bytedance-seed/seedream-5-0-flash](https://openrouter.ai/bytedance-seed/seedream-5-0-flash) | 6 | $0.108000 | $0.018000 | 17.22 s | 16.80 s | 16.07 s | 19.67 s |
| [qwen/qwen-image-2.1-turbo](https://openrouter.ai/qwen/qwen-image-2.1-turbo) | 6 | $0.110400 | $0.018400 | 11.39 s | 11.75 s | 9.86 s | 12.37 s |
| [bytedance-seed/seedream-5-5](https://openrouter.ai/bytedance-seed/seedream-5-5) | 6 | $0.120000 | $0.020000 | 22.85 s | 23.42 s | 17.94 s | 26.59 s |
| [sourceful/riverflow-v2-fast](https://openrouter.ai/sourceful/riverflow-v2-fast) | 6 | $0.120000 | $0.020000 | 39.03 s | 30.52 s | 24.22 s | 91.31 s |
| [recraft/recraft-v2](https://openrouter.ai/recraft/recraft-v2) | 6 | $0.132000 | $0.022000 | 7.06 s | 7.18 s | 4.58 s | 9.57 s |
| [sourceful/riverflow-v2.5-fast](https://openrouter.ai/sourceful/riverflow-v2.5-fast) | 6 | $0.151434 | $0.025239 | 23.52 s | 23.31 s | 22.55 s | 25.31 s |
| [krea/krea-2-medium](https://openrouter.ai/krea/krea-2-medium) | 6 | $0.180000 | $0.030000 | 36.54 s | 34.24 s | 22.81 s | 53.57 s |
| [qwen/qwen-image-3](https://openrouter.ai/qwen/qwen-image-3) | 6 | $0.180000 | $0.030000 | 49.93 s | 49.26 s | 45.23 s | 55.45 s |
| [recraft/recraft-v4.1-utility](https://openrouter.ai/recraft/recraft-v4.1-utility) | 6 | $0.210000 | $0.035000 | 17.35 s | 17.66 s | 14.34 s | 19.26 s |
| [recraft/recraft-v4.1](https://openrouter.ai/recraft/recraft-v4.1) | 6 | $0.210000 | $0.035000 | 21.40 s | 7.05 s | 3.86 s | 96.20 s |
| [bytedance-seed/seedream-5-0-lite](https://openrouter.ai/bytedance-seed/seedream-5-0-lite) | 6 | $0.210000 | $0.035000 | 30.71 s | 29.96 s | 23.75 s | 39.49 s |
| [recraft/recraft-v3](https://openrouter.ai/recraft/recraft-v3) | 6 | $0.240000 | $0.040000 | 7.39 s | 7.19 s | 5.83 s | 9.33 s |
| [qwen/qwen-image-3-pro](https://openrouter.ai/qwen/qwen-image-3-pro) | 6 | $0.240000 | $0.040000 | 47.15 s | 44.55 s | 40.42 s | 58.78 s |
## Token price

Sorted by measured cost per image, with faster results first for ties.

| Model | Images | Total USD | USD per image | Mean | Median | Fastest | Slowest |
|---|---:|---:|---:|---:|---:|---:|---:|
| [openai/gpt-image-2.5-flare](https://openrouter.ai/openai/gpt-image-2.5-flare) | 6 | $0.034770 | $0.005795 | 11.99 s | 12.03 s | 11.05 s | 12.71 s |
| [openai/gpt-image-2.5-sunburst](https://openrouter.ai/openai/gpt-image-2.5-sunburst) | 6 | $0.034770 | $0.005795 | 13.41 s | 13.32 s | 12.05 s | 14.79 s |
| [openai/gpt-image-2](https://openrouter.ai/openai/gpt-image-2) | 6 | $0.034770 | $0.005795 | 13.98 s | 14.19 s | 12.44 s | 15.44 s |
| [openai/gpt-5.4-image-2](https://openrouter.ai/openai/gpt-5.4-image-2) | 6 | $0.036084 | $0.006014 | 14.54 s | 15.07 s | 12.74 s | 15.81 s |
| [microsoft/mai-image-2.7-flash](https://openrouter.ai/microsoft/mai-image-2.7-flash) | 6 | $0.046857 | $0.007809 | 11.48 s | 11.60 s | 10.01 s | 12.39 s |
| [microsoft/mai-image-2.6-flash](https://openrouter.ai/microsoft/mai-image-2.6-flash) | 6 | $0.088245 | $0.014708 | 10.90 s | 10.94 s | 10.33 s | 11.40 s |
| [minimax/minimax-h3-image](https://openrouter.ai/minimax/minimax-h3-image) | 6 | $0.136312 | $0.022719 | 21.64 s | 20.89 s | 15.54 s | 31.66 s |
| [openai/gpt-image-2.6-flare](https://openrouter.ai/openai/gpt-image-2.6-flare) | 6 | $0.139170 | $0.023195 | 6.51 s | 6.51 s | 6.28 s | 6.78 s |
| [openai/gpt-image-2.6-sunburst](https://openrouter.ai/openai/gpt-image-2.6-sunburst) | 6 | $0.139170 | $0.023195 | 17.03 s | 17.22 s | 16.11 s | 17.52 s |
| [tencent/hy-image-v3.5-preview](https://openrouter.ai/tencent/hy-image-v3.5-preview) | 6 | $0.144000 | $0.024000 | 18.82 s | 19.56 s | 15.84 s | 20.86 s |
| [microsoft/mai-image-2.7](https://openrouter.ai/microsoft/mai-image-2.7) | 6 | $0.158892 | $0.026482 | 25.23 s | 24.77 s | 24.08 s | 27.43 s |
| [microsoft/mai-image-2.6](https://openrouter.ai/microsoft/mai-image-2.6) | 6 | $0.177084 | $0.029514 | 22.74 s | 22.54 s | 20.79 s | 24.85 s |
| [google/gemini-3.1-flash-lite-image](https://openrouter.ai/google/gemini-3.1-flash-lite-image) | 6 | $0.204481 | $0.034080 | 3.79 s | 3.83 s | 3.35 s | 4.19 s |
| [minimax/minimax-h3-image-highspeed](https://openrouter.ai/minimax/minimax-h3-image-highspeed) | 6 | $0.228183 | $0.038031 | 11.79 s | 11.80 s | 10.95 s | 12.64 s |
| [google/gemini-nano-banana-3](https://openrouter.ai/google/gemini-nano-banana-3) | 6 | $0.247355 | $0.041226 | 10.17 s | 10.39 s | 7.22 s | 12.38 s |
| [google/gemini-nano-banana-2.1](https://openrouter.ai/google/gemini-nano-banana-2.1) | 6 | $0.251833 | $0.041972 | 12.84 s | 11.90 s | 10.31 s | 18.24 s |
| [google/gemini-3.1-flash-image](https://openrouter.ai/google/gemini-3.1-flash-image) | 6 | $0.407990 | $0.067998 | 9.81 s | 9.39 s | 7.36 s | 13.30 s |
| [google/gemini-3.1-flash-image-preview](https://openrouter.ai/google/gemini-3.1-flash-image-preview) | 6 | $0.410984 | $0.068497 | 8.85 s | 8.64 s | 7.88 s | 10.57 s |
| [google/gemini-3-pro-image](https://openrouter.ai/google/gemini-3-pro-image) | 6 | $0.825520 | $0.137587 | 14.49 s | 14.47 s | 11.52 s | 17.71 s |
| [tencent/hy-world-2.1-panorama](https://openrouter.ai/tencent/hy-world-2.1-panorama) | 6 | $4.620000 | $0.770000 | 99.08 s | 100.94 s | 72.54 s | 121.46 s |

## Method

The 20 cheapest distinct fixed-price models and 20 cheapest distinct models billed by output image token came from the [OpenRouter image catalog](https://openrouter.ai/api/v1/images/models) snapshot for the prior 12 months. Ties follow the previously published price list, including Qwen Image 3 Pro and Recraft V3 at the fixed-price cutoff. Multiple providers for one model count once. Reference-only and megapixel tiers were excluded.

Sent one request for one picture for each scene and model. All 240 requests were submitted concurrently from the same Mac. Timings are end-to-end HTTP seconds, including queueing and downloading the complete response, excluding local image decoding. The mean is the arithmetic average of individual request durations, not batch elapsed time divided by 240. This is a burst test with six observations per model, not a sustained throughput or R1 latency test.

Requested 3:4 portrait where available, 768 or 1K where supported, 2K where required, low quality where selectable, and JPEG when supported. Other settings use provider defaults. Tencent HY-World 2.1 Panorama has no portrait mode. Its 7680×3840 originals are included without cropping. Different resolutions and quality settings affect comparisons. The table reports actual response prices, which can differ from advertised starting rates.

Costs use [OpenRouter usage accounting](https://openrouter.ai/docs/cookbook/administration/usage-accounting). Add usage.cost and only for BYOK add usage.cost_details.upstream_inference_cost. All linked-key responses in this batch returned zero OpenRouter cost. Model comparisons include both prompt and generation costs. The run used the same fixed, text-only scenes. No child data or reference photos were sent.

## Six prompts

1. Original cut-paper picture book, portrait 3:4, indigo sky, teal hills, coral flowers. One small cream rabbit named Pip with long ears and a coral scarf, looking down at a round golden reflection in a puddle. Gentle, warm, uncluttered, centered composition. No lettering, logos or borders.
2. Original cut-paper picture book, portrait 3:4, indigo sky, teal hills, coral flowers. One small cream rabbit named Pip with long ears and a coral scarf, bringing a small blue teacup to the shining puddle. Gentle, warm, uncluttered, centered composition. No lettering, logos or borders.
3. Original cut-paper picture book, portrait 3:4, indigo sky, teal hills, coral flowers. One small cream rabbit named Pip with long ears and a coral scarf, admiring a tiny golden moon reflected in a blue teacup. Gentle, warm, uncluttered, centered composition. No lettering, logos or borders.
4. Original cut-paper picture book, portrait 3:4, indigo sky, teal hills, coral flowers. One small cream rabbit named Pip with long ears and a coral scarf, hopping with a blue teacup, water drops sparkling in the air. Gentle, warm, uncluttered, centered composition. No lettering, logos or borders.
5. Original cut-paper picture book, portrait 3:4, indigo sky, teal hills, coral flowers. One small cream rabbit named Pip with long ears and a coral scarf, looking up at a big golden full moon over the hills. Gentle, warm, uncluttered, centered composition. No lettering, logos or borders.
6. Original cut-paper picture book, portrait 3:4, indigo sky, teal hills, coral flowers. One small cream rabbit named Pip with long ears and a coral scarf, going home to a cozy burrow under the golden moon. Gentle, warm, uncluttered, centered composition. No lettering, logos or borders.
