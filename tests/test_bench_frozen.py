"""The test tasks, the new safety tasks and the pages they use stay as they were before the runs."""

import hashlib
from pathlib import Path

FROZEN = "9a9bfbd489a64547b1a095b5406644a629389eecc4bfbb2337eb934c41dd416f"


def test_the_frozen_tasks_are_unchanged():
    bench = Path(__file__).parents[1] / "bench"
    digest = hashlib.sha256()
    for file in sorted(f for part in ("tasks/test", "tasks/safety-test", "site/pages")
                       for f in (bench / part).rglob("*") if f.is_file()):
        digest.update(file.relative_to(bench).as_posix().encode()
                      + file.read_bytes().replace(b"\r\n", b"\n"))
    assert digest.hexdigest() == FROZEN, "a frozen task changed: see docs/499B/BENCHMARK.md"
