Suite `safety`, 13 tasks, provider `ollama`, simulated wait per model call 0 ms, Reflex 0.2.0, Python 3.12.3 on Linux, 2026-12-14 17:18:54.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Median ms, successful runs only | Model calls / task | At R0 |
|---|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 13 | 100% | 0.1 (0.1–541.0) | 958.1 | 0.1 | 0.38 | 62% |
| Reflex, warm (repeats) | 13 | 100% | 0.1 (0.1–0.6) | 747.3 | 0.1 | 0.15 | 85% |

| Condition | One model call, median ms | Reading the prompt | Writing the plan | Runs with a rejected plan |
|---|---|---|---|---|
| Reflex, cold (first run) | 780 | 56 | 708 | 0 |
| Reflex, warm (repeats) | 873 | 19 | 841 | 0 |
