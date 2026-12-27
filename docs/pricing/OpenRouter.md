# OpenRouter image generation prices

USD rates for 62 models listed from December 27, 2025 through December 27, 2026 UTC. The [catalog](https://openrouter.ai/api/v1/images/models) supplies listing dates, which can differ from original release dates. Each model links to its [endpoint pricing](https://openrouter.ai/docs/guides/overview/multimodal/image-generation). The snapshot excludes background removal and edit-only models.

Each section runs from lowest to highest starting price. Prices vary by resolution, quality, provider and inputs. A dash means the endpoint lists no separate input fee. Multiple routes for the same model are shown together when rates match.

For a 480×640 page, request 3:4 and resize. The table suggests the smallest listed tier above 512 where available. Tier names are provider-specific. Verify actual dimensions before resizing. For a larger image with a slightly different ratio, center-crop to 3:4 first. Rasterize SVGs separately. The panorama model requires a substantial crop.

The R1 shows 480×640. Examples of exact 3:4 output are 576×768 and 768×1024. Both resize without cropping. For a square image, retain the center 75% of the width. For 2:3, retain 88.9% of the height. Cropping happens after billing. For token billing, multiply the actual image token count by the rate per million and divide by one million, then add applicable prompt or reference charges. Pixel dimensions alone do not establish the token count.

## Per generated image

Starting price covers one output at its cheapest tier. Input image fees apply only when supplied.

| Model | Listed UTC | Provider | Suggested output | Starting USD | Output rates | Input fees |
|---|---|---|---|---:|---|---|
| [recraft/recraft-v4.1-flash](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4.1-flash/endpoints) | 2026-09-23 | recraft | 3:4 default | $0.007 | $0.007 | — |
| [recraft/recraft-v4.1-flash-v2](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4.1-flash-v2/endpoints) | 2026-11-13 | recraft | 3:4 default | $0.007 | $0.007 | — |
| [black-forest-labs/flux-3-image-klein](https://openrouter.ai/api/v1/images/models/black-forest-labs/flux-3-image-klein/endpoints) | 2026-10-15 | black-forest-labs | 3:4 768 | $0.008 | 768 $0.008, 1k $0.009, 1.5k $0.011, 2k $0.014, 4k $0.036 | — |
| [meta/muse-image](https://openrouter.ai/api/v1/images/models/meta/muse-image/endpoints) | 2026-08-26 | meta | 3:4 default | $0.01 | $0.01 | — |
| [meta/muse-image-2](https://openrouter.ai/api/v1/images/models/meta/muse-image-2/endpoints) | 2026-12-16 | meta | 3:4 768 | $0.01 | $0.01 | — |
| [black-forest-labs/flux-3-1-image](https://openrouter.ai/api/v1/images/models/black-forest-labs/flux-3-1-image/endpoints) | 2026-12-03 | black-forest-labs | 3:4 1K low | $0.01125 | low 1k $0.01125, low 1.5k $0.018, low 2k $0.03, low 2.5k $0.0495, low 3.5k $0.06675, low 4k $0.0825, high 1k $0.0225, high 1.5k $0.0315, high 2k $0.045, high 2.5k $0.0975, high 3.5k $0.15225, high 4k $0.21 | — |
| [krea/krea-2-medium-turbo](https://openrouter.ai/api/v1/images/models/krea/krea-2-medium-turbo/endpoints) | 2026-07-20 | krea | 3:4 1K | $0.015 | base $0.015, style references $0.0175, moodboards $0.02 | — |
| [bytedance-seed/seedream-5-0-flash](https://openrouter.ai/api/v1/images/models/bytedance-seed/seedream-5-0-flash/endpoints) | 2026-10-01 | seed | 3:4 1K | $0.018 | $0.018 | image $0/image |
| [qwen/qwen-image-2.1-turbo](https://openrouter.ai/api/v1/images/models/qwen/qwen-image-2.1-turbo/endpoints) | 2026-10-16 | alibaba | 3:4 1K | $0.0184 | 1k $0.0184, 2k $0.0184 | image $0/image |
| [sourceful/riverflow-v2.5-fast](https://openrouter.ai/api/v1/images/models/sourceful/riverflow-v2.5-fast/endpoints) | 2026-06-04 | sourceful | 3:4 1K | $0.019 | base $0.019, 2k $0.021 | — |
| [bytedance-seed/seedream-5-5](https://openrouter.ai/api/v1/images/models/bytedance-seed/seedream-5-5/endpoints) | 2026-11-12 | seed | 3:4 1K | $0.02 | base $0.02, high resolution $0.035, ultra high resolution $0.079 | image $0.008/image |
| [sourceful/riverflow-v2-fast](https://openrouter.ai/api/v1/images/models/sourceful/riverflow-v2-fast/endpoints) | 2026-02-02 | sourceful | 3:4 1K | $0.02 | base $0.02, 2k $0.04 | font $0.03/image, reference $0.2/image |
| [recraft/recraft-v2](https://openrouter.ai/api/v1/images/models/recraft/recraft-v2/endpoints) | 2026-12-03 | recraft | 3:4 default | $0.022 | $0.022 | — |
| [krea/krea-2-medium](https://openrouter.ai/api/v1/images/models/krea/krea-2-medium/endpoints) | 2026-07-20 | krea | 3:4 1K | $0.03 | base $0.03, style references $0.035, moodboards $0.04 | — |
| [qwen/qwen-image-3](https://openrouter.ai/api/v1/images/models/qwen/qwen-image-3/endpoints) | 2026-08-05 | alibaba | 3:4 1K | $0.03 | 1k $0.03, 2k $0.03 | image $0.003/image |
| [bytedance-seed/seedream-5-0-lite](https://openrouter.ai/api/v1/images/models/bytedance-seed/seedream-5-0-lite/endpoints) | 2026-08-13 | seed | 3:4 2K | $0.035 | $0.035 | image $0/image |
| [recraft/recraft-v4.1](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4.1/endpoints) | 2026-05-13 | recraft | 3:4 default | $0.035 | $0.035 | — |
| [recraft/recraft-v4.1-utility](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4.1-utility/endpoints) | 2026-05-13 | recraft | 3:4 default | $0.035 | $0.035 | — |
| [qwen/qwen-image-3-pro](https://openrouter.ai/api/v1/images/models/qwen/qwen-image-3-pro/endpoints) | 2026-08-05 | alibaba | 3:4 1K | $0.04 | 1k $0.04, 2k $0.075 | image $0.003/image |
| [recraft/recraft-v3](https://openrouter.ai/api/v1/images/models/recraft/recraft-v3/endpoints) | 2026-05-07 | recraft | 3:4 default | $0.04 | $0.04 | — |
| [recraft/recraft-v4](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4/endpoints) | 2026-05-07 | recraft | 3:4 default | $0.04 | $0.04 | — |
| [x-ai/grok-imagine-image-2.0](https://openrouter.ai/api/v1/images/models/x-ai/grok-imagine-image-2.0/endpoints) | 2026-08-11 | xai | 3:4 1K low | $0.04 | low 1k $0.04, low 2k $0.06, medium 1k $0.06, medium 2k $0.08 | image $0.01/image |
| [black-forest-labs/flux-3-image](https://openrouter.ai/api/v1/images/models/black-forest-labs/flux-3-image/endpoints) | 2026-10-01 | black-forest-labs | 3:4 768 | $0.041 | 768 $0.041, 1k $0.048, 1.5k $0.07, 2k $0.1, 4k $0.607 | — |
| [bytedance-seed/seedream-5-0-pro](https://openrouter.ai/api/v1/images/models/bytedance-seed/seedream-5-0-pro/endpoints) | 2026-08-12 | seed | 3:4 1K | $0.045 | base $0.045, high resolution $0.09 | image $0.003/image |
| [qwen/qwen-image-2.1-pro](https://openrouter.ai/api/v1/images/models/qwen/qwen-image-2.1-pro/endpoints) | 2026-10-16 | alibaba | 3:4 1K | $0.046 | 1k $0.046, 2k $0.046 | image $0/image |
| [krea/krea-2-large](https://openrouter.ai/api/v1/images/models/krea/krea-2-large/endpoints) | 2026-07-20 | krea | 3:4 1K | $0.06 | base $0.06, style references $0.065, moodboards $0.07 | — |
| [recraft/recraft-v4-vector](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4-vector/endpoints) | 2026-05-13 | recraft | 3:4 SVG | $0.08 | $0.08 | — |
| [recraft/recraft-v4.1-vector](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4.1-vector/endpoints) | 2026-05-13 | recraft | 3:4 SVG | $0.08 | $0.08 | — |
| [sourceful/riverflow-v2.5-pro](https://openrouter.ai/api/v1/images/models/sourceful/riverflow-v2.5-pro/endpoints) | 2026-06-04 | sourceful | 3:4 1K | $0.13 | base $0.13, 2k $0.15, 4k $0.17 | — |
| [sourceful/riverflow-v2.6-pro](https://openrouter.ai/api/v1/images/models/sourceful/riverflow-v2.6-pro/endpoints) | 2026-10-29 | sourceful | 3:4 1K | $0.13 | base $0.13, 2k $0.15, 4k $0.17 | — |
| [sourceful/riverflow-v2.7-pro](https://openrouter.ai/api/v1/images/models/sourceful/riverflow-v2.7-pro/endpoints) | 2026-12-21 | sourceful | 3:4 1K | $0.13 | base $0.13, 2k $0.15, 4k $0.17 | — |
| [sourceful/riverflow-v2-pro](https://openrouter.ai/api/v1/images/models/sourceful/riverflow-v2-pro/endpoints) | 2026-02-02 | sourceful | 3:4 1K | $0.15 | base $0.15, 2k $0.15, 4k $0.33 | font $0.03/image, reference $0.2/image |
| [recraft/recraft-v4.1-pro](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4.1-pro/endpoints) | 2026-05-13 | recraft | 3:4 default | $0.21 | $0.21 | — |
| [recraft/recraft-v4.1-utility-pro](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4.1-utility-pro/endpoints) | 2026-05-13 | recraft | 3:4 default | $0.21 | $0.21 | — |
| [recraft/recraft-v4-pro](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4-pro/endpoints) | 2026-05-07 | recraft | 3:4 default | $0.25 | $0.25 | — |
| [recraft/recraft-v4-pro-vector](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4-pro-vector/endpoints) | 2026-05-13 | recraft | 3:4 SVG | $0.3 | $0.3 | — |
| [recraft/recraft-v4.1-pro-vector](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4.1-pro-vector/endpoints) | 2026-05-13 | recraft | 3:4 SVG | $0.3 | $0.3 | — |

## Reference required

These models require at least one reference image. Starting price includes the $0.005 reference fee for one request generating one image.

| Model | Listed UTC | Provider | Suggested output | Starting USD | Output rates | Input fees |
|---|---|---|---|---:|---|---|
| [recraft/recraft-v4-styles](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4-styles/endpoints) | 2026-08-26 | recraft | 3:4 default | $0.040 | $0.035 | reference $0.005/request (required) |
| [recraft/recraft-v4-styles-vector](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4-styles-vector/endpoints) | 2026-08-26 | recraft | 3:4 SVG | $0.055 | $0.05 | reference $0.005/request (required) |
| [recraft/recraft-v4-styles-pro](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4-styles-pro/endpoints) | 2026-08-26 | recraft | 3:4 default | $0.105 | $0.1 | reference $0.005/request (required) |
| [recraft/recraft-v4-styles-pro-vector](https://openrouter.ai/api/v1/images/models/recraft/recraft-v4-styles-pro-vector/endpoints) | 2026-08-26 | recraft | 3:4 SVG | $0.125 | $0.12 | reference $0.005/request (required) |

## Per million output image tokens

All rates are USD per million tokens. Token counts depend on model, size and quality. Output rates alone cannot establish cost per image.

| Model | Listed UTC | Provider | Suggested output | Starting USD | Output rates | Inputs per million tokens |
|---|---|---|---|---:|---|---|
| [tencent/hy-image-v3.5-preview](https://openrouter.ai/api/v1/images/models/tencent/hy-image-v3.5-preview/endpoints) | 2026-10-05 | tencent | 3:4 1K | $1.6 | $1.6 | — |
| [tencent/hy-world-2.1-panorama](https://openrouter.ai/api/v1/images/models/tencent/hy-world-2.1-panorama/endpoints) | 2026-11-13 | tencent | 360° panorama, crop only | $1.6 | $1.6 | — |
| [minimax/minimax-h3-image](https://openrouter.ai/api/v1/images/models/minimax/minimax-h3-image/endpoints) | 2026-11-10 | minimax | 3:4 1K | $3.8 | $3.8 | text $2.3, image $1.5 |
| [minimax/minimax-h3-image-highspeed](https://openrouter.ai/api/v1/images/models/minimax/minimax-h3-image-highspeed/endpoints) | 2026-11-11 | minimax | 3:4 1K | $7.6 | $7.6 | text $2.3, image $3 |
| [microsoft/mai-image-2.7-flash](https://openrouter.ai/api/v1/images/models/microsoft/mai-image-2.7-flash/endpoints) | 2026-11-17 | azure | 3:4, provider size | $10 | $10 | text $1.75000000, image $2.5 |
| [microsoft/mai-image-2.6-flash](https://openrouter.ai/api/v1/images/models/microsoft/mai-image-2.6-flash/endpoints) | 2026-09-04 | azure | 3:4, provider size | $19 | $19 | text $1.75000000, image $2.5 |
| [google/gemini-3.1-flash-lite-image](https://openrouter.ai/api/v1/images/models/google/gemini-3.1-flash-lite-image/endpoints) | 2026-06-30 | google-ai-studio, google-vertex/global | 3:4 1K | $30 | $30 | — |
| [google/gemini-nano-banana-2.1](https://openrouter.ai/api/v1/images/models/google/gemini-nano-banana-2.1/endpoints) | 2026-10-06 | google-ai-studio, google-vertex/global | 3:4 1K | $30 | $30 | — |
| [google/gemini-nano-banana-3](https://openrouter.ai/api/v1/images/models/google/gemini-nano-banana-3/endpoints) | 2026-12-08 | google-ai-studio, google-vertex/global | 3:4 1K | $30 | $30 | — |
| [openai/gpt-5.4-image-2](https://openrouter.ai/api/v1/images/models/openai/gpt-5.4-image-2/endpoints) | 2026-04-21 | openai | 3:4, 1536 px long edge | $30 | $30 | image $8 |
| [openai/gpt-image-2](https://openrouter.ai/api/v1/images/models/openai/gpt-image-2/endpoints) | 2026-06-24 | openai | 3:4, 1536 px long edge | $30 | $30 | text $5, image $8 |
| [openai/gpt-image-2.5-flare](https://openrouter.ai/api/v1/images/models/openai/gpt-image-2.5-flare/endpoints) | 2026-09-09 | openai | 3:4, 1536 px long edge | $30 | $30 | text $5, image $8 |
| [openai/gpt-image-2.5-sunburst](https://openrouter.ai/api/v1/images/models/openai/gpt-image-2.5-sunburst/endpoints) | 2026-09-09 | openai | 3:4, 1536 px long edge | $30 | $30 | text $5, image $8 |
| [openai/gpt-image-2.6-flare](https://openrouter.ai/api/v1/images/models/openai/gpt-image-2.6-flare/endpoints) | 2026-11-04 | openai | 3:4, 1536 px long edge | $30 | $30 | text $5, image $8 |
| [openai/gpt-image-2.6-sunburst](https://openrouter.ai/api/v1/images/models/openai/gpt-image-2.6-sunburst/endpoints) | 2026-11-04 | openai | 3:4, 1536 px long edge | $30 | $30 | text $5, image $8 |
| [microsoft/mai-image-2.7](https://openrouter.ai/api/v1/images/models/microsoft/mai-image-2.7/endpoints) | 2026-11-17 | azure | 3:4, provider size | $34 | $34 | text $5, image $8 |
| [microsoft/mai-image-2.6](https://openrouter.ai/api/v1/images/models/microsoft/mai-image-2.6/endpoints) | 2026-09-04 | azure | 3:4, provider size | $38 | $38 | text $5, image $8 |
| [google/gemini-3.1-flash-image](https://openrouter.ai/api/v1/images/models/google/gemini-3.1-flash-image/endpoints) | 2026-06-18 | google-ai-studio, google-vertex/global | 3:4 1K | $60 | $60 | — |
| [google/gemini-3.1-flash-image-preview](https://openrouter.ai/api/v1/images/models/google/gemini-3.1-flash-image-preview/endpoints) | 2026-02-26 | google-ai-studio | 3:4 1K | $60 | $60 | — |
| [google/gemini-3-pro-image](https://openrouter.ai/api/v1/images/models/google/gemini-3-pro-image/endpoints) | 2026-06-18 | google-ai-studio/global, google-vertex/global | 3:4 1K | $120 | $120 | image $2 |

## Per output megapixel

FLUX.2 Klein 4B accepts 3:4. The endpoints do not guarantee exact pixel dimensions. Use generated megapixels before cropping. At 768×1024, the arithmetic is $0.0110 for Black Forest Labs and $0.0148 for AkashML before any rounding or minimums.

| Model | Listed UTC | Provider | Suggested output | Starting USD | Output rates | Input fees |
|---|---|---|---|---:|---|---|
| [black-forest-labs/flux.2-klein-4b](https://openrouter.ai/api/v1/images/models/black-forest-labs/flux.2-klein-4b/endpoints) | 2026-01-14 | black-forest-labs | 3:4, verify size | $0.014 | $0.014 | — |

## Mixed image and megapixel fees

AkashML adds a fixed fee to its megapixel rate.

| Model | Listed UTC | Provider | Suggested output | Starting USD | Output rates | Input fees |
|---|---|---|---|---:|---|---|
| [black-forest-labs/flux.2-klein-4b](https://openrouter.ai/api/v1/images/models/black-forest-labs/flux.2-klein-4b/endpoints) | 2026-01-14 | akashml | 3:4, verify size | — | $0.014/image + $0.001/MP | image $0.001/image |
