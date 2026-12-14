Suite `safety`, 13 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.10 on Windows, 2026-12-14 10:33:45.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 13 | 100% | 0.2 (0.1–491.6) | 1026.9 | 0.2 | 0.38 | 62% |
| Reflex, warm (repeats) | 13 | 100% | 0.1 (0.1–1.3) | 708.4 | 0.1 | 0.15 | 85% |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 700 | 47 | 621 | 0 |
| Reflex, warm (repeats) | 821 | 13 | 772 | 0 |
