Suite `dev`, 15 tasks, provider `gemini`, simulated wait per model call 0 ms, Reflex 0.1.0, Python 3.12.10 on Windows, 2026-12-01 06:35:23.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Model calls / task | At R0 |
|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 1373.9 (1124.1–1671.7) | 2247.6 | 0.86 | 14% |
| Reflex, warm (repeats) | 15 | 93% | 5.8 (3.4–10.4) | 412.6 | 0.07 | 93% |
| B2 Tool-ReAct (first run) | 15 | 87% | 4661.5 (3643.0–10890.4) | 33313.6 | 2.64 | 0% |
| B2 Tool-ReAct (repeats) | 15 | 80% | 4094.1 (3453.8–7820.5) | 25966.8 | 2.50 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 1373.9 vs 4661.5 ms (71% lower) | 1493.6 vs 10971.4 ms (86% lower) | 0.86 vs 2.64 |
| Repeats | 5.8 vs 4094.1 ms (99.8% lower) | 352.3 vs 9235.2 ms (96% lower) | 0.07 vs 2.50 |

Latency excludes 34.0 s of free-tier rate-limit waiting (HTTP 429 retries) across all runs; the raw totals are in the JSON file.

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: apps-01 (b2_cold: 'text editor' not in running_apps); files-01 (b2_warm: Documents/*.pdf: 0 != 3); web-01 (b2_warm: 'https://northsouth.edu' not in opened_urls).
