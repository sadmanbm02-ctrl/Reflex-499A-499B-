Plan-only test of 40 requests (26 from the dev tasks, 14 extra requests written after the prompt was frozen). 2026-12-22.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 40/40 | 14/14 | 862 | 53 |
| qwen3:8b | off | 40/40 | 14/14 | 870 | 53 |
