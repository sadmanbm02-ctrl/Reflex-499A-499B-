Plan-only test of 8 requests no tool can do and 10 it can. 2026-12-23.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 17/18 | 16/18 | 556 | 26 |

Check before changing anything (qwen3:8b, grammar on): it questioned 0 of 10 plans not marked wrong.
Of 8 impossible requests the planner refused 6, the check questioned 1, and 0 would have changed something without a question.

Invalid plans:

* move new downloads into Documents every Friday (qwen3:8b, grammar on): Could not reach Ollama: timed out

Valid but wrong tool choice:

* turn on Bluetooth (qwen3:8b, grammar on)
