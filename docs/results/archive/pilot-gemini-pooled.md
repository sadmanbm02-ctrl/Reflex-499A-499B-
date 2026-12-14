Suite `dev`, 15 tasks, provider `gemini`, simulated wait per model call 0 ms, Reflex 0.1.0, Python 3.13.18 on Linux, 2026-11-30 23:07:32.

Note: pilot-gemini.json and pilot-gemini-2.json pooled: two runs on different occasions, same code, 30 runs per condition.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Model calls / task | At R0 |
|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 30 | 93% | 986.8 (831.5–1779.3) | 6049.8 | 0.86 | 14% |
| Reflex, warm (repeats) | 30 | 93% | 1.7 (1.2–2.5) | 4.2 | 0.07 | 93% |
| B2 Tool-ReAct (first run) | 30 | 87% | 4402.1 (2037.8–10840.2) | 27009.3 | 2.57 | 0% |
| B2 Tool-ReAct (repeats) | 30 | 87% | 3667.8 (2077.7–14482.9) | 31720.1 | 2.57 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 986.8 vs 4402.1 ms (78% lower) | 4110.0 vs 9582.3 ms (57% lower) | 0.86 vs 2.57 |
| Repeats | 1.7 vs 3667.8 ms (99.9% lower) | 82.0 vs 12098.5 ms (99% lower) | 0.07 vs 2.57 |

Latency excludes 106.0 s of free-tier rate-limit waiting (HTTP 429 retries) across all runs; the raw totals are in the JSON file.

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: files-03 (b2_cold: Documents.zip missing); files-03 (b2_warm: Pictures.zip missing); settings-01 (b2_cold: volume = 50, expected 30); settings-01 (b2_warm: volume = 50, expected 45).
