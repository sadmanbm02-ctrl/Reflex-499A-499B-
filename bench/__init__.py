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

CSE499A ships the 14-task development subset in tasks/dev. CSE499B completes
DeskBench-50 (15 dev + 35 frozen test tasks), the 20-task safety suite, the
8-task forge suite and the B1 Vision-ReAct / B2 Tool-ReAct baselines.
"""
