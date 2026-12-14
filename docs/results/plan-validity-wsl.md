Plan-only test of 40 requests (26 from the dev tasks, 14 extra requests written after the prompt was frozen). 2026-12-14.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:4b | on | 40/40 | 13/14 | 657 | 60 |
| qwen3:4b | off | 40/40 | 14/14 | 7128 | 708 |
| qwen3:8b | on | 40/40 | 14/14 | 1024 | 58 |
| qwen3:8b | off | 40/40 | 14/14 | 994 | 60 |

Valid but wrong tool choice:

* Click the Send button in my email program (qwen3:4b, grammar on)
