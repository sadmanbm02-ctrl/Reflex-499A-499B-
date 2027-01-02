"""
pdf.join, pdf.pages, pdf.count, photos.change and files.shrink: the everyday jobs for which people
upload private papers to websites. The work is done in reflex/workshop.py.
"""

from __future__ import annotations

import functools
import os
import re
import shutil
from collections.abc import Callable
from importlib.util import find_spec
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from reflex import workshop as shop
from reflex.core.context import Cancelled
from reflex.core.schemas import ToolResult
from reflex.tools.files import _undo_created_file, _unique
from reflex.tools.registry import register
from reflex.tools.web import safe_name

INSTALL = 'PDFs and photos need two small packages: pip install -e ".[papers]"'
# The planner hears of these tools only for a request that names PDFs or photos and such a job.
_THINGS = (r"pdfs?|photos?|pictures?|pics?|images?|screenshots?|scans?|signature|jpe?gs?|pngs?|"
           r"webps?")
_JOBS = (r"merg(?:e|ing)|combin(?:e|ing)|join|(?:in ?to|to|as|in) (?:an? |one |single )*pdfs?|"
         r"glue|stitch|together|square|pages?|split|resiz(?:e|ing)|crop|pixels?|px|"
         r"\d+ ?(?:x|\u00d7|by) ?\d+|"
         r"(?:to|as|into) (?:an? )?(?:jpe?g|png|webp)s?|(?:jpe?g|png|webp) (?:version|copy)|"
         r"smaller|shrink|compress|reduce|"
         r"\d+ ?(?:kb|mb)|location|gps|metadata")
_SAID = "In the user's own words, e.g. "
_ALONE = "The tool finds them: never guess a folder, no files.find before it"
WHEN = rf"(?=.*\b(?:{_THINGS})\b)(?=.*\b(?:{_JOBS})\b)"


def _cannot(args: BaseModel, ctx) -> str | None:
    return None if all(map(find_spec, ("PIL", "pypdfium2"))) else INSTALL


def _says_why(run: Callable) -> Callable:
    """``Cannot`` is an answer for the user, not a fault."""
    @functools.wraps(run)
    def tool(args, ctx) -> ToolResult:
        try:
            return run(args, ctx)
        except shop.Cannot as exc:
            return ToolResult(ok=False, message=f"{str(exc).rstrip('.')}.")
    return tool


def _beside(file: Path, ctx) -> Path:
    """Next to the original; a camera card or a system folder is left alone."""
    return file.parent if ctx.is_inside_home(file) and os.access(
        file.parent, os.W_OK) else ctx.resolve("~/Downloads")


def _save(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path = _unique(path)
    path.write_bytes(data)
    return path


def _each(files: list, work: Callable, ctx) -> list:
    """``work`` for each file, several at the same time, and the Stop key ends it."""
    def one(file):
        if ctx.cancelled():
            raise Cancelled()
        return work(file)

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(shop.AT_ONCE) as pool:
        return list(pool.map(one, files))


def _made(made: Path, paths: list[Path], files: list[Path], note: str, ctx, **more) -> ToolResult:
    size = sum(p.stat().st_size for p in paths)
    return ToolResult(
        output={"path": str(made), "paths": [str(p) for p in paths], "bytes": size,
                "originals": [str(f) for f in files], **more},
        inverse={"path": str(made)}, message=f"created {ctx.pretty(made)} ({note}"
                                             f"{', ' if note else ''}{shop.shown(size)})")


def _copies(files: list[Path], work: Callable, label: str, notes: list[str], ctx) -> ToolResult:
    """One copy next to the original, or all copies in one new folder there: one undo."""
    done = _each(files, work, ctx)
    notes = list(dict.fromkeys([*notes, *(note for *_, note in done if note)]))
    folder = _beside(files[0], ctx)
    if len(files) == 1:
        data, ending, _ = done[0]
        made = _save(folder / f"{f'{files[0].stem} {label}'.strip()}.{ending}", data)
        return _made(made, [made], files, ", ".join(notes), ctx)
    made = _unique(folder / (label or done[0][1]))
    paths = [_save(made / f"{file.stem}.{ending}", data)
             for file, (data, ending, _) in zip(files, done, strict=True)]
    return _made(made, paths, files, ", ".join([f"{len(paths)} files", *notes[:2]]), ctx)


def _small_enough(files: list[Path], limit: int) -> ToolResult | None:
    """For one file that is under the limit: nobody needs a copy of it."""
    if len(files) > 1 or not limit or (size := files[0].stat().st_size) > limit:
        return None
    return ToolResult(output={"path": str(files[0]), "paths": [], "originals": []}, message=(
        f"{files[0].name} has only {shop.shown(size)}, so nothing was changed"))


# ---------------------------------------------------------------------- #
# photos.change
# ---------------------------------------------------------------------- #
class ChangeArgs(BaseModel):
    files: list[str] | str = Field(
        description=f"{_SAID}'me.jpg' or 'the photos in my Trip folder'. {_ALONE}")
    size: str = Field("", description="In pixels: '300x300', '800 wide', or 'square'")
    under: str = Field("", description="Largest file size, e.g. '100 KB'")
    to: str = Field("", description="jpg, png or webp")


def _verify_change(args: BaseModel, result: ToolResult, ctx) -> bool:
    """Read back: the file size, the pixels, and that nothing tells where it was taken."""
    from PIL import Image

    exact = re.fullmatch(r"(\d+)\D+?(\d+)\D*", getattr(args, "size", ""))
    for path in map(Path, result.output["paths"]):
        if args.under and path.stat().st_size > shop.file_size(args.under):
            return False
        if path.suffix.lower() == ".pdf":  # shrink has compared its pages
            continue
        with Image.open(path) as im:
            if exact and im.size != (int(exact[1]), int(exact[2])):
                return False
        if shop.place_data(path):
            return False
    return True


@register("photos.change", "Copies of photos with another size in pixels, under a file size, as "
          "jpg, png or webp, or (with no option) only without their location data. Never changes "
          "the originals.", ChangeArgs, verify=_verify_change, undo=_undo_created_file,
          outputs=["path", "paths", "originals"], cannot=_cannot, when=WHEN)
@_says_why
def change(args: ChangeArgs, ctx) -> ToolResult:
    files = shop.find_files(args.files, ctx, shop.PHOTOS)
    limit = shop.file_size(args.under) if args.under else 0
    if not args.size and not args.to:
        if limit:
            return _shrink(files, limit, ctx)
        return _copies(files, shop.change, "without location", ["without location data"], ctx)
    said = args.files if isinstance(args.files, str) else ""

    def work(file: Path) -> tuple[bytes, str, str]:
        # A cut signature is useless; a cut photo is what a form wants.
        whole = bool(re.search(r"(?<![a-z])sign(?:ature)?s?(?![a-z])", f"{said} {file.stem}", re.I))
        return shop.change(file, args.size, limit, args.to, whole)

    size = re.sub(r"^an? | ?(?:x|\u00d7|\*|\bby\b) ?(?=\d)",
                  lambda m: "" if m[0].startswith("a") else "x", args.size.strip())
    return _copies(files, work, size, [], ctx)


# ---------------------------------------------------------------------- #
# files.shrink
# ---------------------------------------------------------------------- #
class ShrinkArgs(BaseModel):
    files: list[str] | str = Field(description=f"{_SAID}'report.pdf'. {_ALONE}")
    under: str = Field(description="Largest file size of each, e.g. '2 MB'")


def _shrink(files: list[Path], limit: int, ctx) -> ToolResult:
    if enough := _small_enough(files, limit):
        return enough

    def work(file: Path) -> tuple[bytes, str, str]:
        small = file.stat().st_size <= limit
        if file.suffix.lower() == ".pdf":
            return (file.read_bytes() if small else shop.shrink(file, limit,
                                                                cancelled=ctx.cancelled)), "pdf", ""
        return shop.change(file) if small else shop.change(file, limit=limit)

    return _copies(files, work, f"under {shop.shown(limit)}", [], ctx)


@register("files.shrink", "Copies of PDFs or photos that are smaller than a file size. The text of "
          "a PDF stays text.", ShrinkArgs, verify=_verify_change, undo=_undo_created_file,
          outputs=["path", "paths", "originals"], cannot=_cannot, when=WHEN)
@_says_why
def shrink(args: ShrinkArgs, ctx) -> ToolResult:
    return _shrink(shop.find_files(args.files, ctx, shop.PHOTOS | shop.PDFS),
                   shop.file_size(args.under), ctx)


# ---------------------------------------------------------------------- #
# pdf.join
# ---------------------------------------------------------------------- #
class JoinArgs(BaseModel):
    files: list[str] | str = Field(
        description=f"{_SAID}'cv.pdf and letter.pdf' or 'the photos in my Trip folder', in their "
                    f"order. {_ALONE}")
    dest: str = Field("", description="Name of the new PDF")
    under: str = Field("", description="Largest file size, e.g. '5 MB'")


def _dest(said: str, usual: str, first: Path, ctx) -> Path:
    name = said.strip().strip('"') or usual
    path = ctx.resolve(name) if re.search(r"[\\/]", name) else _beside(first, ctx) / safe_name(name)
    return path if path.suffix.lower() == ".pdf" else path.with_name(f"{path.name}.pdf")


def _verify_pdf(args: BaseModel, result: ToolResult, ctx) -> bool:
    import pypdfium2 as pdfium

    for path in map(Path, result.output["paths"]):
        with shop._PDFIUM:
            pdf = pdfium.PdfDocument(path)
            pages = len(pdf)
            pdf.close()
        if pages != result.output["pages"]:
            return False
        if (under := getattr(args, "under", "")) and path.stat().st_size > shop.file_size(under):
            return False
    return True


@register("pdf.join", "Put PDFs and photos into one new PDF, in the given order.", JoinArgs,
          verify=_verify_pdf, undo=_undo_created_file, outputs=["path", "originals"],
          cannot=_cannot, when=WHEN)
@_says_why
def join(args: JoinArgs, ctx) -> ToolResult:
    from reflex.rules import names

    files = shop.find_files(args.files, ctx, shop.PHOTOS | shop.PDFS)
    limit = shop.file_size(args.under) if args.under else 0
    if len(files) == 1 and files[0].suffix.lower() == ".pdf":
        raise shop.Cannot(f"{files[0].name} is one PDF already. Name at least two files")
    folder = files[0].parent
    own = all(f.parent == folder for f in files) and folder not in shop._home_folders(ctx)
    dest = _dest(args.dest, files[0].stem if len(files) == 1 else folder.name if own else "Joined",
                 files[0], ctx)
    data, pages = shop.join(files, limit, ctx.cancelled)
    if ctx.cancelled():
        raise Cancelled()
    made = _save(dest, data)
    return _made(made, [made], files, f"{names(files, 4)}; {pages} page{'s' * (pages > 1)}", ctx,
                 pages=pages)


# ---------------------------------------------------------------------- #
# pdf.count
# ---------------------------------------------------------------------- #
class CountArgs(BaseModel):
    file: str = Field(description=f"{_SAID}'book.pdf'. {_ALONE}")


@register("pdf.count", "Say how many pages a PDF has.", CountArgs, outputs=["pages"],
          cannot=_cannot, when=WHEN)
@_says_why
def count(args: CountArgs, ctx) -> ToolResult:
    found = {file: shop.page_count(file) for file in shop.find_files(args.file, ctx, shop.PDFS)}
    said = "; ".join(f"{file.name} has {n} page{'s' * (n != 1)}" for file, n in found.items())
    return ToolResult(output={"pages": sum(found.values())}, message=said)


# ---------------------------------------------------------------------- #
# pdf.pages
# ---------------------------------------------------------------------- #
class PagesArgs(BaseModel):
    file: str = Field(description=f"{_SAID}'book.pdf'. {_ALONE}")
    pages: str = Field("all", description="e.g. '2-5, 8', 'first 3', 'last' or 'all'")
    do: Literal["keep", "remove", "split", "pictures"] = Field(
        "keep", description="keep: a PDF with only these pages; remove: one without them; split: "
                            "a PDF for each page; pictures: a picture of each page")
    dest: str = Field("", description="Name of the new PDF")
    to: str = Field("jpg", description="For pictures: jpg or png")


def _verify_pages(args: PagesArgs, result: ToolResult, ctx) -> bool:
    if args.do != "pictures":
        return _verify_pdf(args, result, ctx)
    from PIL import Image

    for path in result.output["paths"]:
        with Image.open(path) as im:
            im.verify()
    return len(result.output["paths"]) == result.output["pages"]


@register("pdf.pages", "Take pages out of a PDF, remove pages, split it, or save its pages as "
          "pictures. Makes a new file.", PagesArgs, verify=_verify_pages, undo=_undo_created_file,
          outputs=["path", "originals"], cannot=_cannot, when=WHEN)
@_says_why
def pages(args: PagesArgs, ctx) -> ToolResult:
    files = shop.find_files(args.file, ctx, shop.PDFS)
    if len(files) > 1:
        raise shop.Cannot(f"I can do this with one PDF at a time, and there are {len(files)}")
    file, folder = files[0], _beside(files[0], ctx)
    said = re.sub(r"^(?:(?:the|its) )?(?:pages? )?", "", args.pages.strip(), flags=re.I)
    several = "s" if re.search(r"\W", said) else ""
    label = said if "page" in said else f"{said} page{several}" if re.match(
        "first|last", said, re.I) else f"page{several} {said}"
    if args.do == "keep" and said.lower() in ("", "all", "all pages", "every page"):
        raise shop.Cannot("That would be the same PDF again. Say which pages, for example 2-5")
    if args.do in ("keep", "remove"):
        data, count = shop.with_pages(file, args.pages, args.do == "remove")
        word = "without " if args.do == "remove" else ""
        made = _save(_dest(args.dest, f"{file.stem} {word}{label}", file, ctx), data)
        return _made(made, [made], files, f"{count} page{'s' * (count > 1)}", ctx, pages=count)
    if args.do == "split":
        parts, ending = shop.single_pages(file, args.pages), "pdf"
    else:
        ending = "png" if args.to.lower().lstrip(".").startswith("png") else "jpg"
        parts = shop.page_pictures(file, args.pages, ending)
    made, paths = _unique(folder / f"{file.stem} pages"), []
    for n, data in parts:
        if ctx.cancelled():
            raise Cancelled()
        paths.append(_save(made / f"{file.stem} page {n}.{ending}", data))
    if len(paths) == 1:  # no folder for a single page
        paths = [_save(folder / paths[0].name, paths[0].read_bytes())]
        shutil.rmtree(made)
        made = paths[0]
    what = "PDF" if args.do == "split" else "picture"
    note = f"{len(paths)} {what}{'s' * (len(paths) > 1)}"
    return _made(made, paths, files, note, ctx, pages=1 if args.do == "split" else len(paths))
