Suite `dev`, 15 tasks, provider `gemini`, simulated wait per model call 0 ms, Reflex 0.1.0, Python 3.13.18 on Linux, 2026-11-30 23:07:32.

Note: Second real-model run, same code as pilot-gemini.json. One B2 row of inapp-01 re-scored with the tightened checker (see 'rechecked').

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Model calls / task | At R0 |
|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 1429.0 (923.8–3599.3) | 14485.3 | 0.86 | 14% |
| Reflex, warm (repeats) | 15 | 93% | 1.7 (1.3–3.3) | 4.2 | 0.07 | 93% |
| B2 Tool-ReAct (first run) | 15 | 80% | 5612.4 (2126.9–17393.3) | 27009.3 | 2.50 | 0% |
| B2 Tool-ReAct (repeats) | 15 | 93% | 2108.7 (1534.9–3667.8) | 22487.9 | 2.64 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 1429.0 vs 5612.4 ms (75% lower) | 4705.7 vs 11128.9 ms (58% lower) | 0.86 vs 2.50 |
| Repeats | 1.7 vs 2108.7 ms (99.9% lower) | 99.1 vs 5641.4 ms (98% lower) | 0.07 vs 2.64 |

Latency excludes 68.0 s of free-tier rate-limit waiting (HTTP 429 retries) across all runs; the raw totals are in the JSON file.

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: files-03 (b2_cold: Documents.zip missing); settings-01 (b2_cold: volume = 50, expected 30).
