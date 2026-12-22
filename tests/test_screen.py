"""R3 pointing: both looks must agree, and the screen never leaves this machine."""

import pytest

from reflex.adapters.base import NotSupported
from reflex.perception import screen

SIZE = (1000, 600)


def answers(*replies):
    queue = list(replies)
    return lambda png, prompt: queue.pop(0)


def test_locate_accepts_only_when_both_looks_agree():
    pytest.importorskip("mss")
    rgb = bytes(SIZE[0] * SIZE[1] * 3)
    first = {"found": True, "x": 500, "y": 500}  # pixel (500, 300); the crop starts at (260, 150)
    same = {"found": True, "x": 500, "y": 500}
    assert screen.locate(rgb, SIZE, "Export", answers(first, same)) == (500, 300)
    elsewhere = {"found": True, "x": 100, "y": 100}
    assert screen.locate(rgb, SIZE, "Export", answers(first, elsewhere)) is None
    assert screen.locate(rgb, SIZE, "Export", answers(first, {"found": False})) is None
    assert screen.locate(rgb, SIZE, "Export", answers({"found": False})) is None
    out_of_range = {"found": True, "x": 1500, "y": 500}
    assert screen.locate(rgb, SIZE, "Export", answers(out_of_range)) is None


def test_a_remote_model_is_never_given_the_screen():
    with pytest.raises(NotSupported):
        screen.ollama_asker("http://example.com:11434", "lfm3-vl:2b")
