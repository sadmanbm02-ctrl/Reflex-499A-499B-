"""Save a picture of the screen. Windows, and Linux on X11."""

from __future__ import annotations

import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from reflex.core.schemas import ToolResult
from reflex.tools.registry import register
from reflex.tools.web import park


class CaptureArgs(BaseModel):
    folder: str = Field("~/Pictures", description="Where to save it")


def _verify(args: CaptureArgs, result: ToolResult, ctx) -> bool:
    return Path(result.output["path"]).read_bytes()[:4] == b"\x89PNG"


def _undo(inverse: dict, ctx) -> None:
    path = Path(inverse["path"])
    park(path, ctx)
    if inverse["new_folder"] and not any(path.parent.iterdir()):
        path.parent.rmdir()


@register("screen.capture", "Take a screenshot of the whole screen and save it as a picture.",
          CaptureArgs, verify=_verify, undo=_undo, outputs=["path"])
def capture(args: CaptureArgs, ctx) -> ToolResult:
    folder = ctx.resolve(args.folder)
    path = folder / f"screenshot {datetime.datetime.now():%Y-%m-%d %H.%M.%S.%f}.png"
    image = ctx.adapter.screenshot()
    new_folder = not folder.exists()
    folder.mkdir(parents=True, exist_ok=True)
    path.write_bytes(image)
    return ToolResult(output={"path": str(path)},
                      inverse={"path": str(path), "new_folder": new_folder},
                      message=f"saved {ctx.pretty(path)}")
