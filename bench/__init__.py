"""
DeskBench harness (proposal Section 6.1).

    tasks/<suite>/*.yaml   one task per file: request, setup, executable checker
    setup/                 puts the sandbox machine into the task's start state
    checkers/              decides success from the final state (never from Reflex's own claim)
    run.py                 runs every task cold (empty skill library) and warm (repeat)
    rounds.py              the main comparison: all agents on the test tasks, in three rounds
    analyze.py             prints success rate, median / p90 latency, model calls, R0 share and
                           whether H1 to H5 are reached
    results/               JSON results of each run (not committed)

DeskBench has 16 development tasks (tasks/dev), 35 test tasks that are frozen since before
the first run (tasks/test), 22 safety tasks (tasks/safety, tasks/safety-test), and the
baselines B1 Vision-ReAct and B2 Tool-ReAct. Rules: docs/499B/BENCHMARK.md.
"""
