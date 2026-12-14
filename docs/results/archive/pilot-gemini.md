Suite `dev`, 15 tasks, provider `gemini`, simulated wait per model call 0 ms, Reflex 0.1.0, Python 3.13.18 on Linux, 2026-11-30 03:36:44.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Model calls / task | At R0 |
|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 831.5 (671.6–1004.6) | 6049.8 | 0.86 | 14% |
| Reflex, warm (repeats) | 15 | 93% | 1.5 (1.0–2.3) | 4.6 | 0.07 | 93% |
| B2 Tool-ReAct (first run) | 15 | 93% | 2875.0 (1509.9–8937.1) | 31679.3 | 2.64 | 0% |
| B2 Tool-ReAct (repeats) | 15 | 80% | 14592.3 (3288.3–29793.9) | 40610.3 | 2.50 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 831.5 vs 2875.0 ms (71% lower) | 3514.3 vs 8035.7 ms (56% lower) | 0.86 vs 2.64 |
| Repeats | 1.5 vs 14592.3 ms (99.9% lower) | 65.0 vs 18555.6 ms (99.6% lower) | 0.07 vs 2.50 |

Latency excludes 38.0 s of free-tier rate-limit waiting (HTTP 429 retries) across all runs; the raw totals are in the JSON file.

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.

Unexpected failures: files-03 (b2_warm: Pictures.zip missing); settings-01 (b2_warm: volume = 50, expected 45).
