"""
Reflex core: the OS-neutral brain of the system.

    schemas.py   data contracts (Plan, Step, Risk, ...)
    context.py   RunContext passed to every tool
    validate.py  checks a plan against the tool registry before it runs
    planner.py   rung R1: one model call -> a whole plan
    executor.py  runs plans (parallel where possible), verifies, journals for undo
    verifier.py  calls each tool's verify() and times it
    router.py    the Reflex Ladder: R0 -> R1 -> (R2 -> R3 in CSE499B)
"""
