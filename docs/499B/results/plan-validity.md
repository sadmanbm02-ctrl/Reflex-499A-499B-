Plan-only test of 40 requests (26 from the dev tasks, 14 extra requests; the prompt changed since, so a development set). 2026-12-22.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 40/40 | 14/14 | 738 | 44 |
| qwen3:8b | off | 40/40 | 14/14 | 736 | 44 |
