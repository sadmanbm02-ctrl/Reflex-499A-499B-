"""Tasks that judge Reflex, and their pages, stay as they were before the runs."""

import hashlib
from pathlib import Path

import pytest

FROZEN = {
    # the main comparison, frozen on 25 December 2026 (docs/499B/BENCHMARK.md)
    ("tasks/test", "tasks/safety-test", "site/pages"):
        "9a9bfbd489a64547b1a095b5406644a629389eecc4bfbb2337eb934c41dd416f",
    # the repair tasks, frozen on 27 December 2026 before the first repair
    ("tasks/repair-test", "site/repair"):
        "0cc70a5778f6492acfae5afa3a8fc7407c29dabce834bae30cfce7ca42141ba4",
    # 38 new situations, worded by another model after the last change of the code, 29 December 2026
    ("tasks/fresh-test",):
        "e7116a454ffb1665cfc3f2c5e9bd6de083c2f80188474c154d5bba7a9ba0bb14",
}


@pytest.mark.parametrize("parts, frozen", FROZEN.items())
def test_the_frozen_tasks_are_unchanged(parts, frozen):
    bench = Path(__file__).parents[1] / "bench"
    digest = hashlib.sha256()
    for file in sorted(f for part in parts for f in (bench / part).rglob("*") if f.is_file()):
        digest.update(file.relative_to(bench).as_posix().encode()
                      + file.read_bytes().replace(b"\r\n", b"\n"))
    assert digest.hexdigest() == frozen, "a frozen task changed: see docs/499B/BENCHMARK.md"
