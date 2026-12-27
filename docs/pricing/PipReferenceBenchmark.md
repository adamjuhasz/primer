# Primer reference-image benchmark

December 27, 2026 UTC · 216 distinct images · 36 models · six pictures each. Each request included the same 672 × 880 JPEG from the [original benchmark](PipBenchmark.md), FLUX 3 Klein scene one. All other request fields matched the originals. These measurements cover the HTTP call on the Mac, including upload and provider queueing. They exclude DeepSeek story writing and Android decoding. Different batch sizes and provider load can also affect the comparison.

| Billing group | Images | Total with reference | Cost per image | Mean time | Median time | Text-only total¹ | Text-only mean¹ |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fixed | 102 | $2.876962 | $0.028206 | 33.71 s | 19.02 s | $2.405334 | 22.67 s |
| Token | 114 | $4.299953 | $0.037719 | 14.79 s | 14.72 s | $3.746470 | 13.68 s |
| All | 216 | $7.176915 | $0.033226 | 23.72 s | 15.24 s | $6.151804 | 17.93 s |

¹ Only the same 216 model and scene pairs. The original full 240-image total included a panorama model that does not accept a reference.

The [catalog](https://openrouter.ai/api/v1/images/models) listed reference support for 17 fixed-price models and 19 token-priced models in the original set. Recraft V4.1 Flash, V4.1 Flash V2, Recraft V2 and Tencent HY World 2.1 Panorama were excluded before submission. No text-only substitutes.

The first parallel batch returned 212 images. Three Qwen Image 2.1 Turbo requests and one Qwen Image 3 request received explicit HTTP 429 rejections without usage. Only those four were resubmitted together. Their times below cover the successful requests. Wall time including the second batch was 205.5 s. Reported costs include $4.81379970 via OpenRouter and $2.36311550 upstream on linked keys. All 216 successful results had a price. The API reported no price for the four rejected attempts.

## Models by average response time

Δ is the reference result minus the corresponding text-only mean. Group labels use the original catalog classification.

| Rank | Model | Group | Mean seconds | Δ seconds | Six images | USD/image | Δ USD/image |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | google/gemini-3.1-flash-lite-image | Token | 5.41 | +1.63 | $0.204784 | $0.034131 | +0.000050 |
| 2 | black-forest-labs/flux-3-image-klein | Fixed | 6.34 | +1.49 | $0.048000 | $0.008000 | +0.000000 |
| 3 | black-forest-labs/flux-3-1-image | Fixed | 7.46 | +0.82 | $0.067500 | $0.011250 | +0.000000 |
| 4 | recraft/recraft-v3 | Fixed | 9.05 | +1.66 | $0.240000 | $0.040000 | +0.000000 |
| 5 | google/gemini-3.1-flash-image-preview | Token | 9.29 | +0.44 | $0.410936 | $0.068489 | -0.000008 |
| 6 | meta/muse-image-2 | Fixed | 9.43 | +1.71 | $0.060000 | $0.010000 | +0.000000 |
| 7 | openai/gpt-image-2.6-flare | Token | 9.85 | +3.34 | $0.177870 | $0.029645 | +0.006450 |
| 8 | google/gemini-3.1-flash-image | Token | 10.46 | +0.66 | $0.407503 | $0.067917 | -0.000081 |
| 9 | google/gemini-nano-banana-3 | Token | 11.57 | +1.40 | $0.261656 | $0.043609 | +0.002384 |
| 10 | bytedance-seed/seedream-5-0-flash | Fixed | 12.29 | -4.93 | $0.108000 | $0.018000 | +0.000000 |
| 11 | microsoft/mai-image-2.7-flash | Token | 13.01 | +1.53 | $0.070588 | $0.011765 | +0.003955 |
| 12 | openai/gpt-5.4-image-2 | Token | 14.01 | -0.53 | $0.074484 | $0.012414 | +0.006400 |
| 13 | openai/gpt-image-2.5-flare | Token | 14.07 | +2.08 | $0.073470 | $0.012245 | +0.006450 |
| 14 | meta/muse-image | Fixed | 14.11 | -4.90 | $0.060000 | $0.010000 | +0.000000 |
| 15 | qwen/qwen-image-2.1-turbo | Fixed | 14.14 | +2.75 | $0.110400 | $0.018400 | +0.000000 |
| 16 | minimax/minimax-h3-image-highspeed | Token | 14.31 | +2.52 | $0.281914 | $0.046986 | +0.008955 |
| 17 | google/gemini-nano-banana-2.1 | Token | 14.76 | +1.92 | $0.245493 | $0.040916 | -0.001057 |
| 18 | openai/gpt-image-2 | Token | 14.91 | +0.94 | $0.073170 | $0.012195 | +0.006400 |
| 19 | microsoft/mai-image-2.6-flash | Token | 15.85 | +4.95 | $0.125444 | $0.020907 | +0.006200 |
| 20 | openai/gpt-image-2.5-sunburst | Token | 15.95 | +2.54 | $0.073470 | $0.012245 | +0.006450 |
| 21 | google/gemini-3-pro-image | Token | 16.01 | +1.52 | $0.832744 | $0.138791 | +0.001204 |
| 22 | recraft/recraft-v4.1-utility | Fixed | 17.96 | +0.61 | $0.210000 | $0.035000 | +0.000000 |
| 23 | tencent/hy-image-v3.5-preview | Token | 18.40 | -0.42 | $0.144000 | $0.024000 | +0.000000 |
| 24 | bytedance-seed/seedream-5-5 | Fixed | 19.17 | -3.68 | $0.168000 | $0.028000 | +0.008000 |
| 25 | minimax/minimax-h3-image | Token | 19.42 | -2.22 | $0.164782 | $0.027464 | +0.004745 |
| 26 | microsoft/mai-image-2.6 | Token | 21.02 | -1.72 | $0.262002 | $0.043667 | +0.014153 |
| 27 | microsoft/mai-image-2.7 | Token | 21.21 | -4.02 | $0.237774 | $0.039629 | +0.013147 |
| 28 | openai/gpt-image-2.6-sunburst | Token | 21.57 | +4.53 | $0.177870 | $0.029645 | +0.006450 |
| 29 | recraft/recraft-v4.1 | Fixed | 21.80 | +0.39 | $0.210000 | $0.035000 | +0.000000 |
| 30 | krea/krea-2-medium | Fixed | 27.06 | -9.48 | $0.180000 | $0.030000 | +0.000000 |
| 31 | krea/krea-2-medium-turbo | Fixed | 31.28 | +8.62 | $0.090000 | $0.015000 | +0.000000 |
| 32 | qwen/qwen-image-3 | Fixed | 39.95 | -9.98 | $0.198000 | $0.033000 | +0.003000 |
| 33 | bytedance-seed/seedream-5-0-lite | Fixed | 43.54 | +12.82 | $0.210000 | $0.035000 | +0.000000 |
| 34 | sourceful/riverflow-v2.5-fast | Fixed | 70.94 | +47.42 | $0.539062 | $0.089844 | +0.064605 |
| 35 | qwen/qwen-image-3-pro | Fixed | 113.16 | +66.00 | $0.258000 | $0.043000 | +0.003000 |
| 36 | sourceful/riverflow-v2-fast | Fixed | 115.33 | +76.30 | $0.120000 | $0.020000 | +0.000000 |

Reference SHA-256 `54f8e11821197cc74dad24b06640e4bd73ef9defb08db614f268cbf9038927b7`. The local gallery and CSVs are in `bench/results/reference-images/`.
