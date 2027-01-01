"""
files.to_table - receipts, invoices, forms and other papers into one table (CSE499B).
A model on this computer reads, code checks the amounts: see reflex/papers.py.
"""

from __future__ import annotations

import re
from importlib.util import find_spec
from pathlib import Path

from pydantic import BaseModel, Field, field_validator
from pydantic.json_schema import SkipJsonSchema

from reflex.adapters.base import NotSupported
from reflex.core.context import Cancelled
from reflex.core.schemas import ToolResult
from reflex.tools.files import _as_list, _unique
from reflex.tools.registry import register
from reflex.tools.web import park

# The planner hears of this tool only if a request names papers and a table to MAKE, or money
# papers and what to do with their amounts. Shown for "open the receipts table" or "copy the
# invoice sheet" too, it made those plans worse. "Documents" and "Pictures" are mostly folders.
_MONEY = r"receipts?|invoices?|bills?|scans?|scanned"
_PAPERS = (rf"{_MONEY}|papers?|paperwork|forms?|statements?|tickets?|slips?|cards?|letters?|"
           r"certificates?|pdfs?|photos?|images?|screenshots?|"
           r"(?<!\bin )(?<!\bto )(?<!\bmy )(?<!\bfrom )(?<!\binto )"
           r"(?:documents?|pictures?)(?! folder)")
_TABLE = r"(?:tables?|excel|spread ?sheets?|sheets?|xlsx|csv)\b(?! folder)"
_NEW = r"(?:(?:an?|one|the|my|new|single|excel|csv) )*"
_MAKE = (rf"\b(?:into|to|as) {_NEW}{_TABLE}|\bin (?:an?|one) {_NEW}{_TABLE}|\A\W*{_NEW}{_TABLE}|"
         rf"\b(?:put|enter|type|write|record|log|list|collect|save)\b.*\bin {_TABLE}|"
         r"\b(?:make|create|build|write|generate|produce|prepare|give me|get me|need|want)\b.*"
         rf"\b(?:an?|one) (?:\w+ ){{0,2}}{_TABLE}")
_AMOUNTS = (r"\b(?:add(?:ed|ing)?|total) up\b|\b(?:i|we|have) spen[dt]\b|\b(?:extract|collect|list|"
            r"read|get|take|pull|copy) (?:out )?(?:(?:the|all|my) )*(?:totals?|amounts?|dates?|"
            r"data|prices?|sums?|figures?|numbers?|details)\b")
WHEN = (rf"(?=.*\b(?:{_PAPERS})\b)(?=.*(?:{_MAKE}))|"
        rf"(?=.*\b(?:{_MONEY})\b)(?=.*(?:{_AMOUNTS}))")
INSTALL = 'Reading papers needs three small packages: pip install -e ".[papers]"'


class ToTableArgs(BaseModel):
    papers: list[str] | str = Field(description="The folder with the photos, scans or PDFs "
                                          "(no files.find needed), or a list of files")
    columns: list[str] = Field(description="What to read from each paper, e.g. shop, date, total")
    dest: str = Field(description="Path of the .xlsx or .csv file to create")
    # Set by a rule for "add it to receipts.xlsx", and never offered to the model.
    add: SkipJsonSchema[bool] = False

    @field_validator("columns")
    @classmethod
    def _names(cls, columns: list[str]) -> list[str]:
        names = dict.fromkeys(" ".join(c.split()).lower() for c in columns)
        wanted = [n for n in names if n not in ("", "file", "check")]  # these two are always there
        if not 1 <= len(wanted) <= 12:
            raise ValueError("name 1 to 12 things to read from each paper")
        return wanted


def _files(args: ToTableArgs, ctx) -> list[Path]:
    from reflex.papers import KINDS

    def order(file: Path) -> list:  # "scan 2" before "scan 10"
        return [int(p) if p.isdecimal() else p for p in re.split(r"(\d+)", file.name.casefold())]

    def inside(folder: Path) -> list[Path]:
        return sorted((f for f in folder.iterdir() if f.suffix.lower() in KINDS
                       and f.is_file() and not f.name.startswith(".")), key=order)

    files: list[Path] = []
    for raw in _as_list(args.papers):
        path = ctx.resolve(raw)
        if not path.is_dir():
            files.append(path)
        elif own := inside(path):
            files += own
        else:  # "the receipts in my downloads" can be the one folder there that has papers
            below = [f for p in path.iterdir() if p.is_dir() and (f := inside(p))]
            files += below[0] if len(below) == 1 else []
    return list(dict.fromkeys(files))


def _dest(args: ToTableArgs, ctx) -> Path:
    dest = ctx.resolve(args.dest)
    if dest.is_dir():
        return dest / "papers.xlsx"
    return dest if dest.suffix.lower() in (".xlsx", ".csv") else dest.with_suffix(".xlsx")


def _cannot_read(args: BaseModel, ctx) -> str | None:
    if not all(map(find_spec, ("PIL", "pypdfium2", "openpyxl"))):
        return INSTALL
    try:
        ctx.reader()
    except NotSupported as exc:
        return str(exc)
    return None


def _cannot(args: ToTableArgs, ctx) -> str | None:
    from reflex.papers import in_use, table_columns

    if why := _cannot_read(args, ctx):
        return why
    if args.add and (dest := _dest(args, ctx)).exists():
        try:
            table_columns(dest)
        except ValueError as exc:
            return f"I cannot add to {ctx.pretty(dest)}: {exc}"
        if in_use(dest):
            return f"{ctx.pretty(dest)} is open in another program. Close it there first"
    return None


def _verify(args: ToTableArgs, result: ToolResult, ctx) -> bool:
    from reflex.papers import files_in_table

    names = files_in_table(Path(result.output["path"]))
    if "added" in result.output:
        return all(names[r - 2] == name for r, name in result.output["added"])
    return len(names) == result.output["papers"]


def _undo(inverse: dict, ctx) -> None:
    path, added = Path(inverse["path"]), inverse.get("added")
    park(path, ctx, copy=bool(added))
    if added and path.exists():
        from reflex.papers import take_from_table

        take_from_table(path, added)


@register("files.to_table", "Read receipts, invoices, scans or other papers (photos, PDFs) into "
          "one Excel or CSV table, a row per paper, with the amounts checked.", ToTableArgs,
          verify=_verify, undo=_undo, outputs=["path", "papers", "to_look_at"],
          cannot=_cannot, when=WHEN)
def to_table(args: ToTableArgs, ctx) -> ToolResult:
    from reflex.papers import add_to_table, read_papers, table_columns, write_table

    files = _files(args, ctx)
    for file in files:
        if not file.is_file():  # "done" with a paper missing from the table would be a lie
            return ToolResult(ok=False, message=f"Not found: {ctx.pretty(file)}")
    if not files:
        return ToolResult(ok=False, message="There are no pictures or PDFs to read")
    dest = _dest(args, ctx)
    add = args.add and dest.exists()
    columns = table_columns(dest) if add else args.columns
    papers = read_papers(files, columns, ctx.reader(), ctx.cancelled, ctx.progress)
    if all(p.failed for p in papers) and not (args.add and all(p.broken for p in papers)):
        return ToolResult(ok=False, message=f"{files[0].name}: {papers[0].problems[0]}")
    if add:
        rows = {"added": add_to_table(dest, columns, papers)}
    else:
        rows = {}
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest = _unique(dest)
        write_table(dest, columns, papers)
    look = [p.file.name for p in papers if p.problems]
    checked = sum(bool(p.checked) and not p.problems for p in papers)
    counts = [(checked, "checked"), (len(papers) - checked - len(look), "with nothing to compare"),
              (len(look), "to look at")]
    message = (f"{'added to' if add else 'created'} {ctx.pretty(dest)}: {len(papers)} paper(s), "
               + ", ".join(f"{n} {what}" for n, what in counts if n))
    if look:
        message += f" ({', '.join(look[:3])}{' ...' if len(look) > 3 else ''})"
    return ToolResult(output={"path": str(dest), "papers": len(papers), "to_look_at": look, **rows},
                      inverse={"path": str(dest), **rows}, message=message)


class FindArgs(BaseModel):
    files: list[str]


@register("papers.find", "Which of these files are receipts, invoices or bills.", FindArgs,
          hidden=True, cannot=_cannot_read, outputs=["paths", "unread"])
def find(args: FindArgs, ctx) -> ToolResult:
    from reflex.papers import Unreadable, is_money, open_paper

    read, found, unread, trouble = ctx.reader(), [], [], None
    for file in map(ctx.resolve, args.files):
        if ctx.cancelled():
            raise Cancelled()
        try:
            if is_money(open_paper(file), read):
                found.append(str(file))
        except Cancelled:
            raise
        except Exception as exc:  # a damaged file is not the end of the others
            unread.append(f"{file.name} could not be read: {exc}")
            trouble = trouble if isinstance(exc, Unreadable) else exc
    if trouble and len(unread) == len(args.files):  # the model is away, the files may be fine
        raise trouble
    return ToolResult(output={"paths": found, "unread": unread},
                      message=f"{len(found)} of {len(args.files)} are receipts or invoices")
