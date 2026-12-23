"""The forge suite answers [y/N] for real settings, so its rule is tested."""
from bench.forge_suite import CASES, gate

SLEEP = next(c for c in CASES if c["id"] == "w-sleep")
LINE = "  It will change  timeout standby-timeout-ac: 0 -> 45 minutes\n"


def test_yes_only_for_the_expected_change():
    assert gate("Try it now?", LINE, SLEEP)
    assert not gate("Try it now?", LINE.replace("45", "5"), SLEEP)
    assert not gate("Try it now?", LINE.replace("-ac", "-dc"), SLEEP)
    assert not gate("Try it now?", LINE * 2, SLEEP)
    assert not gate("Try it now?", "  It only reads.\n", SLEEP)
    assert not gate("Keep this tool?", LINE, SLEEP)  # the trial never reported "back"
    assert not gate("Try it now?", LINE, {})  # a read-only task may change nothing


def test_yes_at_run_only_for_the_added_tool_alone():
    ask = "  [confirm] run: run the tool you added, 'forged.x' (d), with {'minutes': 45}"
    assert gate("Proceed?", ask, SLEEP)
    assert gate("Proceed?", ask.replace("run: ", ""), SLEEP)
    assert not gate("Proceed?", ask + "; lock the screen", SLEEP)
    assert not gate("Proceed?", "  [confirm] run: lock the screen; " + ask.strip()[15:], SLEEP)
    assert not gate("Proceed?", "  [confirm] close apps", SLEEP)
