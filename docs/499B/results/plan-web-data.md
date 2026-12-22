Plan-only test of 8 web and data requests (tools and key arguments checked). 2026-12-23.

| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | Median tokens written |
|---|---|---|---|---|---|
| qwen3:8b | on | 8/8 | 8/8 | 1091 | 62 |

Check before changing anything (qwen3:8b, grammar on): it questioned 0 of 8 plans not marked wrong.

Development set (the prompt was tuned against it). All 8 plans use the required tools and key

arguments; 6 of 8 have no extra steps (one also opens the downloaded file, one also reads it).
