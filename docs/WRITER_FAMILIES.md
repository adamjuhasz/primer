# Writer candidates by model family

Research snapshot, 2026-12-29. The strongest evidence for including **GPT-6.1 Terra** is its advantage over Luna even with reasoning off. For Meta, **Muse Ember 1.1** costs less than Glimmer 1.5 and scores higher at the same xhigh effort. Keep both comparisons in the writing trial. None of these public scores measures the appeal of a read-aloud story, continuity after an interruption, or fidelity to a child's suggestion.

## How to read the numbers

The primary table scores come from [Artificial Analysis Intelligence Index v5.1.1](https://artificialanalysis.ai/models/), a nine-evaluation composite covering knowledge, professional tasks, programming and science. Scores are index points. The model pages are live and can change versions. **NR** means the evaluator's non-reasoning configuration. An unqualified score means the evaluator presented a single result without an effort label. Missing results stay blank or marked unavailable. Effort names are provider-specific. For a fast writer, use the matching effort column where available.

Prices are USD per million uncached input / output tokens from the local [OpenRouter catalog](https://openrouter.ai/api/v1/models) snapshot `.local/writer-compare/models.json` (SHA-256 `615a654c95c31da38f7de32d5c919a16e79306732c0a15d5ef15c1e26ac56f3c`). These are the prompt and completion fields multiplied by one million. Provider choice, cache hits, reasoning tokens and retries affect the actual bill. The role links lead to vendor material.

## OpenAI and Meta

| Exact route and vendor | Input / output | NR | Low | Medium | High | Xhigh | Max | Independent source |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| [openai/gpt-6.1-terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra) | 1 / 5 | 28 | 25 | 34 | 38 | 41 | 47 | [Terra](https://artificialanalysis.ai/models/gpt-6-1-terra) |
| [openai/gpt-6-luna](https://developers.openai.com/api/docs/models/gpt-6-luna) | 0.10 / 0.50 | 9 | 9 | 16 | 19 | 21 | 24 | [Luna](https://artificialanalysis.ai/models/gpt-6-luna) |
| [meta/muse-glimmer-1.5](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B) | 0.30 / 1.20 | | | | | 31 | | [Glimmer](https://artificialanalysis.ai/models/muse-glimmer-1-5) |
| [meta/muse-ember-1.1](https://dev.meta.ai/docs/muse-ember) | 0.07 / 0.35 | | | | 34 | 36 | 37 | [Ember](https://artificialanalysis.ai/models/muse-ember-1-1) |

OpenAI explicitly identifies writing as a Terra use case and positions Luna for focused work at volume. Terra costs 10× as much at both token rates. The difference is 19 points without reasoning and 23 at maximum effort. The snapshot's latest numbered standard Terra is 6.1. The Pro entry changes reasoning mode on the same underlying model. A floating family alias or a batch route would make a live comparison harder to reproduce.

Meta targets local inference and agent workflows with the open 30B Glimmer. Ember is a hosted model aimed at high-volume execution. At xhigh, Ember scores 36 versus 31 while charging roughly 23% of Glimmer's input rate and 29% of its output rate. Neither has a verified non-reasoning score here. These distinct product lines supersede the earlier Glimmer 30B and Ember entries in this comparison.

## Other candidates

| Exact route and vendor | Input / output | Independent v5.1.1 score by effort | Product role |
| --- | ---: | --- | --- |
| [google/gemini-3.8-flash](https://deepmind.google/models/model-cards/gemini-3-8-flash/) | 0.825 / 4.125 | [Unavailable](https://artificialanalysis.ai/models/gemini-3-8-flash) | Multimodal Flash with stronger reasoning and coding |
| [google/gemini-3.7-flash](https://deepmind.google/models/model-cards/gemini-3-7-flash/) | 0.75 / 3.75 | [Unavailable](https://artificialanalysis.ai/models/gemini-3-7-flash) | Multimodal reasoning and agent workflows |
| [google/gemini-3.5-flash-lite](https://deepmind.google/models/model-cards/gemini-3-5-flash-lite/) | 0.30 / 2.50 | [Unavailable](https://artificialanalysis.ai/models/gemini-3-5-flash-lite) | High-throughput work with configurable thinking |
| [deepseek/deepseek-v4.1-flash-1214](https://api-docs.deepseek.com/updates/) | 0.015 / 0.06 | [25 NR, 35 low, 37 high, 40 max](https://artificialanalysis.ai/models/deepseek-v4-1-flash) | December 14 update for coding agents and computer use |
| [deepseek/deepseek-v4-pro](https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro) | 0.87894 / 1.5069 | [Unavailable](https://artificialanalysis.ai/models/deepseek-v4-pro) | Large open mixture-of-experts model for reasoning and code |
| [stepfun/step-5](https://platform.stepfun.com/docs/zh/guides/models/step-5) | 1 / 2.70 | [37](https://artificialanalysis.ai/models/step-5) | Flagship for multistep tasks, including professional work and software development |
| [anthropic/claude-haiku-5.5](https://www.anthropic.com/claude-haiku-5-5) | 0.10 / 0.50 | [17 low, 22 medium, 26 high, 31 xhigh, 34 max](https://artificialanalysis.ai/models/claude-haiku-5-5) | Small, fast model for repeatable tasks |
| [moonshotai/kimi-k3.2-flash](https://www.kimi.com/code/docs/en/) | 0.30 / 1.20 | [28 low, 33 medium, 39 high, 41 xhigh, 44 max](https://artificialanalysis.ai/models/kimi-k3-2-flash) | Multimodal reasoning with adjustable effort |
| [minimax/minimax-m4](https://www.minimax.io/blog/m4) | 0.80 / 3.10 | [38 low, 43 max](https://artificialanalysis.ai/models/minimax-m4) | Large open-weight model for complex agent work |
| [mistralai/mistral-5-flash](https://docs.mistral.ai/models/mistral-5-flash) | 0.084 / 0.24 | [37 max](https://artificialanalysis.ai/models/mistral-5-0-flash) | Open mixture-of-experts model with image input |
| [qwen/qwen4-35b-a3b](https://huggingface.co/Qwen/Qwen4-35B-A3B) | 0.02 / 0.15 | [14 NR, 24 xhigh](https://artificialanalysis.ai/models/qwen4-35b-a3b) | Compact open multimodal model |
| [z-ai/glm-5.3-flashx](https://docs.z.ai/guides/overview/pricing) | 0.37 / 1.25 | Exact variant unverified | [Speed-focused FlashX](https://openrouter.ai/z-ai/glm-5.3-flashx) |
| [amazon/ergo-1.0](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-ergo-1-0.html) | 1 / 3 | [35](https://artificialanalysis.ai/models/amazon-ergo) | Enterprise agents and software development |
| [xiaomi/mimo-v2.6-pro](https://mimo.xiaomi.com/mimo-v2-6-material-research/) | 0.435 / 0.87 | [27](https://artificialanalysis.ai/models/mimo-v2-6-pro) | Large model for demanding multistep work |
| [tencent/hy4](https://huggingface.co/tencent/Hy4) | 0.417 / 1.2505 | [32](https://artificialanalysis.ai/models/tencent-hy4) | Long-running workflows across applications |

### Historical scores for models missing from v5.1.1

The [October archive of Artificial Analysis Intelligence Index v4.3.2](https://sxf.si/evaluations/aa-intelligence-index-v4.3.2/) records **41** for Gemini 3.8 Flash high, **39** for Gemini 3.7 Flash high, **22** for Gemini 3.5 Flash-Lite at unspecified effort and **36** for DeepSeek V4 Pro max. This is secondary evidence. The archive flags changed or unavailable original pages. Compare these scores only within this older version. The October DeepSeek Flash entry predates DeepSeek's 1214 update.

### Coverage limits

- **Google** publishes a comparison point on the same no-tools CharXiv Reasoning task in the three model cards above. Flash 3.8 scored 86.2%, Flash 3.7 scored 84.5% and Flash-Lite 3.5 scored 74.5%. This measures chart reasoning. The current independent index pages showed N/A. Older [Flash 3.8](https://artificialanalysis.ai/articles/gemini-3-8-flash), [Flash 3.7](https://artificialanalysis.ai/articles/gemini-3-7-time-frontier) and [Flash-Lite 3.5](https://artificialanalysis.ai/articles/gemini-3-6-flash-3-5-flash-lite-halving-time) release evaluations used an earlier benchmark mix, so their headline scores are excluded.
- **Google BYOK** needs a separate cost check. The writer trial reported a Gemini 3.8 Flash upstream charge above the trial’s Terra cost ceiling, even though the catalog lists both token rates below Terra. The 3.7 listing alone cannot guarantee a lower bill either. Check the upstream receipt for the actual route before making a cost claim.
- **Z.ai** lists Flash and FlashX separately. The [26 max result for GLM-5.3-Flash](https://artificialanalysis.ai/models/glm-5-3-flash) belongs to the other route.
- **DeepSeek Flash** has a generic evaluator URL. Its page explicitly named the 1214 revision on the research date. The 25 NR result is the relevant baseline when reasoning is disabled. Applying the maximum score of 40 to that configuration would overstate the available evidence.

For the actual decision, compare the same story inputs blindly and track how often each route returns usable prose within the reader's latency and cost limits. A general score can justify trying a model. It cannot settle a close call about story quality.
