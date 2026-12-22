Plan-only test of 49 requests (26 from the dev tasks, 23 extra requests; the prompt changed since, so a development set). 2026-12-22.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 49/49 | 23/23 | 595 | 31 |
| qwen3:8b | off | 49/49 | 23/23 | 578 | 31 |
