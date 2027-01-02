"""
PDFs and photos: many into one PDF, pages out of a PDF, a file under a size limit, a photo in the
size that a form asks for (the tools pdf.*, photos.change and files.shrink).

People upload certificates and ID cards to websites for this. Here nothing leaves the computer
and no model is needed. The original is never changed: every result is a new file, and a photo
in it no longer says where it was taken.
"""

from __future__ import annotations

import io
import os
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from reflex.papers import _PDFIUM

PHOTOS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".heic", ".heif"}
PDFS = {".pdf"}
A4 = 842  # the long side in points; a photo becomes a page with this long side
SHARP = 200  # dots per inch: letters on a photographed page stay sharp on paper
LOOK = 3.0  # seconds to look for a file whose folder was not said
AT_ONCE = 6  # photos at the same time


class Cannot(Exception):
    """Why it cannot be done, in words for the user."""


# ---------------------------------------------------------------------- #
# The words of a person -> files
# ---------------------------------------------------------------------- #
_EXT = r"\.(?:pdf|jpe?g|png|webp|bmp|tiff?|gif|hei[cf])\b"
_KIND = (r"(?:pdfs?|photos?|pictures?|pics?|images?|screenshots?|scans?|jpe?gs?|pngs?|webps?)"
         r"(?: files?| documents?)?")
_ALL = rf"(?:(?:all|every|each|both|these|the|my|of) )*{_KIND}"
_ONES = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
_N = rf"(?:\d{{1,3}}|{'|'.join(_ONES)})"
_LAST = (rf"(?:(?:the|my) )?(?:last|latest|newest|most recent)(?: {_N})? {_KIND}"
         r"(?: (?:that )?i (?:just )?(?:downloaded|took|made|got|saved|scanned))?")
# A name ends with its ending, so that "terms and conditions.pdf and b.pdf" are two files.
_NAME = (rf'(?:"[^"]+"|(?!{_ALL} (?:in|from|on|inside|of|into|to|and|together)\b|(?:the )?pages? )'
         # "a 600 x 600 picture from me.jpg" is no name
         rf'[\w~(\[](?:(?!{_EXT}(?:,| |$)| from )[^",;?*<>|])*{_EXT})')
_NEXT = r"(?:, ?(?:and )?| and | & )"
_PLACE = (r"(?: (?:that (?:is|are) )?(?:in|from|on|inside) "
          r"(?:\"[^\"]+\"|(?:the |my )?[\w&-]+(?: [\w&-]+)? folder"
          r"(?: (?:in|inside|on) (?:the |my )?[\w&-]+(?: folder)?)?"
          r"|(?:~|[A-Za-z]:|[\w.&-]+)?[\\/][^\s,]+|(?:the |my )?(?!one\b|an?\b)[\w&-]+))")
_LIST = rf"{_NAME}{_PLACE}?(?:{_NEXT}{_NAME}{_PLACE}?)*"
FILES = rf"(?:{_LIST}|{_LAST}{_PLACE}?|{_ALL}{_PLACE})"


# ---------------------------------------------------------------------- #
# The sentences that need no model (rows for reflex/everyday.py)
# ---------------------------------------------------------------------- #
_UNDER = (r"(?:,? (?:and )?(?:(?:make|keep) (?:it|them) )?(?:that (?:is|are) )?(?:(?:smaller|less|"
          r"lighter|lower) than|under|below|within|at most|up to|not (?:more|bigger|larger) than|"
          r"max(?:imum)?(?: of)?|to|of) (?P<under>\d+(?:[.,]\d+)? ?(?:kb|kilobytes?|k|mb|"
          r"megabytes?|megs?|m))\b(?: in size| each)?)")
_CALLED = (r"(?: (?:and )?(?:called|named|call it|name it|in ?to|as) "
           r"(?P<dest>\"[^\"]+\"|(?<!to )(?<!as )\w[\w ()&'-]*?(?:\.pdf)?|\w[\w ()&'-]*?\.pdf))?")
_ONE_PDF = r"(?:(?:an?|one|single|the same|new|big) )*pdf(?: file| document)?"
_RANGE = rf"{_N}(?: ?(?:-|\u2013|to|until|through) ?{_N})?"
_PAGES = (rf"(?P<pages>(?:the )?pages? {_RANGE}(?:(?:, ?(?:and )?| and )(?:pages? )?{_RANGE})*|"
          rf"(?:the )?(?:first|last) (?:{_N} )?pages?)")
_PDF = rf"(?P<file>(?=[^,]*pdf\b)(?:{_NAME}|{_LAST}){_PLACE}?)"
_FILES = rf"(?P<files>{FILES})"
_PIXELS = (r"(?P<size>\d{2,5} ?(?:x|\u00d7|\*|by) ?\d{2,5}|\d{2,5}(?: ?(?:px|pixels?))? "
           r"(?:wide|high|tall)|(?:an? )?square)(?: ?(?:px|pixels?))?")
_IMAGE = "jpg jpeg png webp bmp tif tiff gif photo photos picture pictures pic pics image images"
_ANY = f"pdf pdfs {_IMAGE} jpgs jpegs pngs webps screenshot screenshots scan scans heic"
_NONE = {"size": "", "under": "", "to": ""}

# (words of which one must be in the sentence, built-in skill, slot values, ways to say it)
ROWS: tuple[tuple[str, str, dict[str, str], str], ...] = (
    ("pdf", "join_pdf", {"dest": "", "under": ""},
     rf"(?:put|turn|make|convert|save|merge|combine|join|bind|add|change|collect) {_FILES}"
     rf"(?: together)? (?:in ?to|in|to|as) {_ONE_PDF}{_CALLED}{_UNDER}?"),
    ("merge combine join", "join_pdf", {"dest": "", "under": ""},
     rf"(?:merge|combine|join) {_FILES}(?: together)?{_CALLED}{_UNDER}?"),
    ("pdf", "join_pdf", {"dest": "", "under": ""},
     rf"(?:make|create|build|give me|i need|i want) {_ONE_PDF} (?:from|of|out of|with) {_FILES}"
     rf"{_CALLED}{_UNDER}?"),
    ("page pages", "pdf_pages", {"do": "keep", "dest": "", "to": ""},
     rf"(?:take|extract|get|save|copy|pull|keep)(?: out)?(?: only)? {_PAGES}(?: out)? "
     rf"(?:of|from|in) {_PDF}{_CALLED}"),
    ("page pages", "pdf_pages", {"do": "remove", "dest": "", "to": ""},
     rf"(?:remove|delete|drop|cut|erase) {_PAGES} (?:of|from|in|out of) {_PDF}{_CALLED}"),
    ("split", "pdf_pages", {"do": "split", "pages": "all", "dest": "", "to": ""},
     rf"split {_PDF}(?: (?:up )?(?:in ?to|by|in) (?:(?:single|separate|individual|one) )*"
     r"(?:pages?|files|pdfs?))?"),
    ("pdf", "pdf_pages", {"do": "pictures", "pages": "all", "dest": ""},
     rf"(?:turn|convert|save|export|change|make) (?:{_PAGES} (?:of|from|in) )?{_PDF} "
     r"(?:in ?to|to|as) (?:an? )?(?P<to>pictures?|images?|photos?|jpe?gs?|pngs?)(?: files?)?"),
    ("pages page", "count_pages", {},
     rf"(?:how many pages (?:does|has|are (?:there )?in|in)|(?:what(?:'?s| is) )?(?:the )?"
     rf"(?:number of pages|page count) (?:of|in)|count the pages (?:of|in)) {_PDF}"
     r"(?: have| has| got)?"),
    (_ANY, "change_photo", _NONE,
     rf"(?:make|resize|change|scale|crop|set|turn|convert)(?: the size of)? {_FILES} "
     rf"(?:in ?to |to |at )?{_PIXELS}{_UNDER}?"),
    (_ANY, "change_photo", _NONE,
     rf"(?:make|create|save|give me) (?:an? )?{_PIXELS} (?:copy|version|photo|picture|image) "
     rf"(?:of|from) {_FILES}{_UNDER}?"),
    ("jpg jpeg png webp jpgs jpegs pngs", "change_photo", _NONE,
     rf"(?:convert|change|turn|save|export|make) {_FILES} (?:in ?to|to|as) (?:an? )?"
     rf"(?P<to>jpe?g|png|webp)s?(?: files?| format)?{_UNDER}?"),
    ("location gps metadata exif", "change_photo", _NONE,
     rf"(?:remove|delete|strip|take|erase|clear|clean)(?: out)? (?:(?:the|its|their|my|all) )*"
     r"(?:(?:gps|location|photo) )?(?:location|gps|metadata|exif)(?: data| info(?:rmation)?| "
     rf"tags?)? (?:from|of|in|out of|on) {_FILES}"),
    ("kb mb k m kilobyte kilobytes megabyte megabytes meg megs", "shrink_file", {},
     rf"(?:make|get|bring|shrink|compress|reduce|cut|resize)(?: the (?:file )?size of)? {_FILES}"
     rf"(?: (?:down|in size))?{_UNDER}"),
)
# these make a new file, and "and open it" can follow
MAKE = {"join_pdf", "pdf_pages", "change_photo", "shrink_file"}
OPEN_IT = re.compile(r"(?:then )?(?:open|show)(?: me)? (?:it|them|that|the (?:new )?"
                     r"(?:file|pdf|photo|picture|folder|result)s?)", re.IGNORECASE)


def _number(word: str) -> int:
    return int(word) if word.isdecimal() else _ONES.index(word.lower()) + 1


def by_name(file: Path) -> list:
    """Sort key: "scan 2" before "scan 10"."""
    return [int(p) if p.isdecimal() else p for p in re.split(r"(\d+)", file.name.casefold())]


def _kinds(words: str, allowed: set[str]) -> set[str]:
    said = re.search(_KIND, words, re.I)[0].lower()
    for start, kinds in (("pdf", PDFS), ("jp", {".jpg", ".jpeg"}), ("png", {".png"}),
                         ("webp", {".webp"}), ("scan", allowed)):
        if said.startswith(start):
            return kinds & allowed
    return PHOTOS & allowed


def _inside(folder: Path, kinds: set[str]) -> list[Path]:
    return sorted((f for f in folder.iterdir() if f.suffix.lower() in kinds and f.is_file()
                   and not f.name.startswith(".")), key=by_name)


def _home_folders(ctx) -> list[Path]:
    from reflex.perception.state import STANDARD_FOLDERS

    folders = [ctx.resolve(f"~/{name}") for name in STANDARD_FOLDERS]
    return [f for f in dict.fromkeys([*folders, ctx.home]) if f.is_dir()]


def _folder(said: str, ctx) -> Path:
    from reflex.rules import _path

    folder = ctx.resolve(_path(said))
    if folder.is_dir():
        return folder
    name = re.sub(r"^(?:the|my) | folder$", "", said.strip('"'), flags=re.I)
    found = []
    for base in _home_folders(ctx):
        with os.scandir(base) as entries:
            found += [Path(e.path) for e in entries if e.name.casefold() == name.casefold()
                      and e.is_dir()]
    if len(found) == 1:
        return found[0]
    raise Cannot(f'I cannot find a folder called "{name}"' if not found else
                 f'There are {len(found)} folders called "{name}": '
                 f"{', '.join(map(ctx.pretty, found))}. Say which one, with its path")


def _place(said: str | None, ctx) -> Path | None:
    """' in my Assignment folder' -> the folder"""
    return _folder(re.sub(r"^ (?:that (?:is|are) )?\w+ ", "", said), ctx) if said else None


def _newest(words: str, folder: Path | None, kinds: set[str], ctx) -> list[Path]:
    """The latest ones, the oldest of them first."""
    count = re.search(rf"(?:last|latest|newest|recent) ({_N}) ", words, re.I)
    places = [folder] if folder else [
        ctx.resolve("~/Pictures/Screenshots")] if "screenshot" in words.lower() else [
        ctx.resolve("~/Downloads")] if kinds == PDFS or "download" in words.lower() else [
        ctx.resolve(f"~/{name}") for name in ("Downloads", "Pictures", "Desktop")]
    files = [f for place in places if place.is_dir() for f in _inside(place, kinds)]
    if not files:
        raise Cannot(f"There is none in {' or '.join(map(ctx.pretty, places))}")

    def came(file: Path) -> float:  # a copied photo keeps the time it was taken
        stat = file.stat()
        return max(stat.st_mtime, getattr(stat, "st_birthtime", 0))

    return sorted(files, key=came)[-(_number(count[1]) if count else 1):]


def _called(name: str, folder: Path | None, ctx, allowed: set[str]) -> Path:
    """The one file with this name, in the folder that was said or wherever it is. "my cv" without
    its ending is enough."""
    from reflex.tools.files import walk

    if re.search(r"[\\/]", name):
        if (path := ctx.resolve(name)).is_file():
            return path
        raise Cannot(f"Not found: {ctx.pretty(path)}")
    shorter = re.sub(r"^(?:(?:the|my) )?(?:(?:file|photo|picture|image|pdf) )?", "", name,
                     flags=re.I)
    for wanted in dict.fromkeys((name.casefold(), shorter.casefold())):
        def is_it(file: Path, wanted=wanted) -> bool:
            return file.name.casefold() == wanted or (
                file.stem.casefold() == wanted and file.suffix.lower() in allowed)

        found = [f for base in ([folder] if folder else _home_folders(ctx))
                 for f in base.iterdir() if is_it(f) and f.is_file()]
        if not found and folder is None:
            until = time.monotonic() + LOOK
            for file in walk(ctx.home):
                if is_it(file):
                    found.append(file)
                elif time.monotonic() > until:
                    break
        found = list(dict.fromkeys(f.resolve() for f in found))
        if len(found) == 1:
            return found[0]
        if found:
            raise Cannot(f"{len(found)} files are called {found[0].name}: "
                         f"{', '.join(map(ctx.pretty, found[:4]))}. Say which one, for example "
                         f'"{found[0].name} in {found[0].parent.name}"')
    raise Cannot(f"I cannot find {shorter}" + (f" in {ctx.pretty(folder)}" if folder else ""))


def find_files(said: list[str] | str, ctx, allowed: set[str]) -> list[Path]:
    """The files that are meant by paths, a folder, or words: "cv.pdf and cover.pdf", "the photos
    in my Assignment folder", "my latest photo"."""
    files: list[Path] = []
    for words in [said] if isinstance(said, str) else said:
        words = " ".join(words.split())
        if (path := ctx.resolve(words)).is_file():
            files.append(path)
            continue
        if path.is_dir():
            files += _inside(path, allowed)
            continue
        if found := re.fullmatch(rf"({_LAST}|{_ALL})({_PLACE})?", words, re.I):
            what, folder = found[1], _place(found[2], ctx)
            if re.fullmatch(_LAST, what, re.I):
                files += _newest(what, folder, _kinds(what, allowed), ctx)
            elif not (here := _inside(folder or ctx.home, _kinds(what, allowed))):
                raise Cannot(f"There is no {re.search(_KIND, what, re.I)[0].rstrip('s')} in "
                             f"{ctx.pretty(folder or ctx.home)}")
            else:
                files += here
            continue
        named = [(m[1].strip('"'), _place(m[2], ctx)) for m in re.finditer(
            rf"(?:^|{_NEXT})({_NAME})({_PLACE})?(?={_NEXT}|$)", words, re.I)]
        if not named and len(names := re.split(_NEXT, words, flags=re.I)) > 1:
            try:  # "my cv and my cover letter"
                files += [_called(name, None, ctx, allowed) for name in names]
                continue
            except Cannot:  # one file with an "and" in its name?
                pass
        for name, folder in named or [(words, None)]:
            # "a.pdf and b.pdf in Documents": both are there
            files.append(_called(name, folder or named and named[-1][1], ctx, allowed))
    files = list(dict.fromkeys(files))
    for file in files:
        if file.suffix.lower() not in allowed:
            raise Cannot(f"{file.name} is not a {'PDF' if allowed == PDFS else 'photo'}"
                         + (" or a PDF" if PDFS < allowed else ""))
    if not files:
        raise Cannot("There is no such file there")
    return files


def file_size(said: str) -> int:
    """'100 KB' -> 100000. Some forms count 1000 bytes and some 1024: this fits both."""
    found = re.fullmatch(r"\D*?(\d+(?:[.,]\d+)?) ?([km])\w*", said.strip(), re.I)
    if not found or not (size := round(float(found[1].replace(",", "."))
                                       * (1000 if found[2].lower() == "k" else 1_000_000))):
        raise Cannot(f'I do not understand the size "{said}". Say for example 100 KB or 2 MB')
    return size


def shown(size: int) -> str:
    return (f"{size / 1_000_000:.1f}".removesuffix(".0") + " MB" if size >= 1_000_000
            else f"{max(1, round(size / 1000))} KB")


# ---------------------------------------------------------------------- #
# Photos
# ---------------------------------------------------------------------- #
# How large a JPEG gets at each quality, compared with quality 80
_CURVE = {95: 2.3, 92: 1.8, 90: 1.55, 85: 1.2, 80: 1.0, 75: .88, 70: .8, 65: .73, 60: .66, 50: .57,
          40: .5, 30: .42}
_BYTES = 0.15  # per pixel, for a JPEG that still looks good: fewer pixels are better than less


@contextmanager
def _photo(file: Path) -> Iterator:
    from PIL import Image

    if file.suffix.lower() in (".heic", ".heif"):
        raise Cannot(f"{file.name}: HEIC photos cannot be read yet. Save it as JPG first")
    try:
        with Image.open(file) as im:
            yield im
    except Cannot:
        raise
    except Exception as exc:  # damaged, cut off, no rights, far too large ...
        raise Cannot(f"{file.name} cannot be opened ({type(exc).__name__})") from exc


def _upright(im, side: int = 0, clear: bool = False):
    """The picture as it is seen: turned, on white where it is transparent, without its data.
    ``side``: no more pixels than this are needed, a large JPEG is then decoded much faster."""
    from PIL import Image, ImageOps

    if side:
        im.draft("RGB", (side, side))
    colours = im.info.get("icc_profile") if im.mode in ("RGB", "RGBA", "P") else None
    im = ImageOps.exif_transpose(im)
    if im.has_transparency_data and not clear:
        white = Image.new("RGBA", im.size, "white")
        white.alpha_composite(im.convert("RGBA"))
        im = white
    im = im.convert("RGBA" if clear and im.has_transparency_data else "RGB")
    im.info = {"icc_profile": colours} if colours else {}
    return im


def _pages_in(im) -> int:  # the second picture in a phone's MPO file belongs to the first
    return 1 if im.format == "MPO" else getattr(im, "n_frames", 1)


def _bytes(im, kind: str = "JPEG", quality: int = 90) -> bytes:
    out = io.BytesIO()
    im.save(out, kind, quality=quality, compress_level=3,  # for PNG: half the time, 5% larger
            **{k: v for k, v in im.info.items() if k == "icc_profile"})
    return out.getvalue()


def _smaller(im, by: float):
    small = im.resize((max(1, round(im.width * by)), max(1, round(im.height * by))),
                      reducing_gap=2.0)
    small.info = im.info
    return small


def _fitting(im, limit: int, kind: str = "JPEG", exact: bool = False) -> bytes:
    """The best looking JPEG of at most ``limit`` bytes. ``exact``: it keeps all its pixels."""
    if not exact and (by := (limit / _BYTES / (im.width * im.height)) ** 0.5) < 1:
        im = _smaller(im, by)
    while True:
        usual = _bytes(im, kind, 80)
        for quality, share in _CURVE.items():
            if len(usual) * share <= limit * 1.05:
                data = usual if quality == 80 else _bytes(im, kind, quality)
                if len(data) <= limit:
                    return data
        if exact or min(im.size) < 32:
            raise Cannot(f"With {im.width} x {im.height} pixels it cannot be smaller than about "
                         f"{shown(len(_bytes(im, kind, 30)) + 1000)}")
        im = _smaller(im, 0.7)


def change(file: Path, size: str = "", limit: int = 0, to: str = "",
           whole: bool = False) -> tuple[bytes, str, str]:
    """(new file, its ending, what was done to it)"""
    from PIL import Image, ImageOps

    wide = high = 0
    square = "square" in size.lower()
    if size and not square:
        if found := re.fullmatch(r"(\d+)\D+?(\d+)(?: ?p\w*)?", size.strip()):
            wide, high = int(found[1]), int(found[2])
        elif found := re.fullmatch(r"(\d+)\D*?(wide|high|tall|width|height|)", size.strip(), re.I):
            wide, high = (int(found[1]), 0) if found[2].lower() in ("wide", "width", "") else (
                0, int(found[1]))
        if not 0 < max(wide, high) <= 12000:
            raise Cannot(f'I do not understand the size "{size}". Say for example 300x300')
    own = "jpg" if file.suffix.lower() in (".jpg", ".jpeg") else file.suffix.lower()[1:]
    to = to.lower().lstrip(".").replace("jpeg", "jpg") or own
    notes = []
    if to not in ("jpg", "png", "webp") or limit and to == "png":
        if to == "png":
            notes.append("as JPG, which is smaller than PNG")
        elif to != own:
            raise Cannot(f"I can save photos as jpg, png or webp, not as {to}")
        to = "jpg"
    kind = {"jpg": "JPEG"}.get(to, to.upper())
    with _photo(file) as im:
        if _pages_in(im) > 1:
            raise Cannot(f"{file.name} has {_pages_in(im)} pictures in it, and I can change only "
                         "single photos")
        if not size and not limit and to == own == "jpg" and im.format in ("JPEG", "MPO"):
            # Only the data goes. The picture is packed again with its own settings.
            turned = Image.Exif()
            turned[0x0112] = im.getexif().get(0x0112, 1)
            out = io.BytesIO()
            if im.format == "JPEG":
                im.save(out, "JPEG", quality="keep", exif=turned,
                        icc_profile=im.info.get("icc_profile"))
            else:
                _plain = im.copy()
                _plain.save(out, "JPEG", quality=95, subsampling=0, exif=turned,
                            icc_profile=im.info.get("icc_profile"))
            return out.getvalue(), to, ""
        im = _upright(im, 2 * max(wide, high), clear=to != "jpg")
        if square:
            wide = high = min(im.size)
        if wide and high:
            if (enough := im.width / im.height / (wide / high)) and not 0.98 < enough < 1.02:
                notes.append("white added, nothing cut off" if whole else
                             "cut at the sides to fit" if enough > 1 else
                             "cut above and below to fit")
            if min(wide / im.width, high / im.height) > 1.5:
                notes.append(f"the photo has only {im.width} x {im.height} pixels")
            colours = im.info
            if whole:
                corner = im.convert("RGB").resize((1, 1), box=(0, 0, *(max(1, s // 20) for s in
                                                                       im.size))).getpixel((0, 0))
                im = ImageOps.pad(im, (wide, high), color=corner)
            else:  # a little more is cut off below: faces are in the upper half
                im = ImageOps.fit(im, (wide, high), centering=(0.5, 0.4))
            im.info = colours
        elif wide or high:
            im = _smaller(im, wide / im.width if wide else high / im.height)
        if limit:
            return _fitting(im, limit, kind, exact=bool(size)), to, ", ".join(notes)
        return _bytes(im, kind, 92), to, ", ".join(notes)


def place_data(file: Path) -> bool:
    """Does this picture still have data about the photo, such as the place?"""
    with _photo(file) as im:
        im.load()
        return bool(set(im.getexif()) - {0x0112}) or any(k in im.info for k in (
            "xmp", "XML:com.adobe.xmp", "comment", "photoshop"))


# ---------------------------------------------------------------------- #
# PDFs. PDFium must not be used by two threads at once, so each function holds its lock.
# ---------------------------------------------------------------------- #
def _open(source: Path | bytes):
    import pypdfium2 as pdfium

    try:
        return pdfium.PdfDocument(source)
    except pdfium.PdfiumError as exc:
        name = source.name if isinstance(source, Path) else "The PDF"
        raise Cannot(f"{name} is " + ("locked with a password" if "password" in str(
            exc).lower() else "damaged, it cannot be opened")) from exc


def _saved(pdf) -> bytes:
    out = io.BytesIO()
    pdf.save(out)
    return out.getvalue()


def _sheets(file: Path, budget: int) -> list[tuple[bytes, int, int]]:
    """(JPEG, width, height) for each page that a picture becomes."""
    from PIL import ImageSequence

    side = round(A4 / 72 * SHARP)
    with _photo(file) as im:
        sheets = []
        for frame in ImageSequence.Iterator(im) if _pages_in(im) > 1 else [im]:
            page = _upright(frame, side)
            if max(page.size) > side:
                page = _smaller(page, side / max(page.size))
            data = _bytes(page, quality=80)
            if budget and len(data) > budget:
                data = _fitting(page, budget)
            sheets.append((data, page.width, page.height))
        return sheets


def _add_photo(pdf, data: bytes, width: int, height: int) -> None:
    import pypdfium2 as pdfium

    scale = A4 / max(width, height)
    page = pdf.new_page(width * scale, height * scale)
    image = pdfium.PdfImage.new(pdf)
    image.load_jpeg(io.BytesIO(data))
    image.set_matrix(pdfium.PdfMatrix().scale(width * scale, height * scale))
    page.insert_obj(image)
    page.gen_content()


def join(files: list[Path], limit: int = 0, cancelled: Callable[[], bool] = lambda: False
         ) -> tuple[bytes, int]:
    """(one PDF with all files in this order, its number of pages)"""
    import pypdfium2 as pdfium

    photos = [f for f in files if f.suffix.lower() != ".pdf"]
    budget = 0
    if limit and photos:
        left = limit * 0.97 - sum(f.stat().st_size for f in files if f not in photos)
        if (budget := int(left / len(photos)) - 1500) < 8000:
            raise Cannot(f"{len(files)} files do not fit in {shown(limit)}")
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(AT_ONCE) as pool:
        sheets = dict(zip(photos, pool.map(
            lambda f: [] if cancelled() else _sheets(f, budget), photos), strict=True))
    with _PDFIUM:
        new = pdfium.PdfDocument.new()
        for file in files:
            if file in sheets:
                for sheet in sheets[file]:
                    _add_photo(new, *sheet)
                continue
            pdf = _open(file)
            if pdf.get_formtype():  # what was typed into a form becomes part of the page
                pdf.init_forms()
                for page in pdf:
                    page.flatten()
            new.import_pages(pdf)
            pdf.close()
        data, pages = _saved(new), len(new)
        new.close()
    if limit and len(data) > limit:
        data = shrink(data, limit, "Together they", cancelled)
    return data, pages


def page_numbers(said: str, count: int) -> list[int]:
    """'pages 2-4 and 8', 'the last 2 pages', 'page one' -> numbers that start at 0"""
    said = re.sub(rf"\b(?:{'|'.join(_ONES)})\b", lambda m: str(_number(m[0])), said.lower())
    if found := re.fullmatch(r"(?:(?:all|every)(?: pages?)? )?(?:except|but|without)(?: for)? (.+)",
                             said):
        out = page_numbers(found[1], count)
        return [n for n in range(count) if n not in out]
    if said in ("", "all", "all pages", "every page"):
        return list(range(count))
    if found := re.fullmatch(r"(?:(?:the|its) )?(first|last)(?: (\d+))?(?: pages?)?", said):
        n = int(found[2] or 1)
        asked = range(1, n + 1) if found[1] == "first" else range(count - n + 1, count + 1)
    else:
        asked = []
        for first, last in re.findall(r"(\d+)(?: ?(?:-|\u2013|to|until|through) ?(\d+))?", said):
            a, b = int(first), int(last or first)
            asked += range(a, b + 1) if a <= b else range(a, b - 1, -1)
    if not asked:
        raise Cannot(f'I do not understand the pages "{said}". Say for example 2-5 or 1, 4')
    if min(asked) < 1 or max(asked) > count:
        raise Cannot(f"It has {count} page{'s' * (count > 1)}, so that does not fit")
    return [n - 1 for n in dict.fromkeys(asked)]


def page_count(file: Path) -> int:
    with _open(file) as pdf:
        return len(pdf)


def with_pages(file: Path, said: str, remove: bool = False) -> tuple[bytes, int]:
    """(a PDF with only these pages, or without them; its number of pages)"""
    with _PDFIUM:
        pdf = _open(file)
        try:
            wanted = page_numbers(said, len(pdf))
            if not remove and wanted != sorted(wanted):  # "pages 3 and 1": in this order
                import pypdfium2 as pdfium

                new = pdfium.PdfDocument.new()
                new.import_pages(pdf, wanted)
                return _saved(new), len(new)
            # Deleting keeps the bookmarks and forms of the others. What was on a deleted page
            # is not in the new file any more.
            for n in reversed(range(len(pdf))):
                if (n in wanted) == remove:
                    pdf.del_page(n)
            if not len(pdf):
                raise Cannot("No page would be left")
            return _saved(pdf), len(pdf)
        finally:
            pdf.close()


def single_pages(file: Path, said: str) -> Iterator[tuple[int, bytes]]:
    """(page number, PDF with this page)"""
    import pypdfium2 as pdfium

    with _PDFIUM:
        pdf = _open(file)
        for n in page_numbers(said, len(pdf)):
            new = pdfium.PdfDocument.new()
            new.import_pages(pdf, [n])
            yield n + 1, _saved(new)
            new.close()
        pdf.close()


def page_pictures(file: Path, said: str, to: str = "jpg") -> Iterator[tuple[int, bytes]]:
    """(page number, picture of this page)"""
    with _PDFIUM:
        pdf = _open(file)
        if pdf.get_formtype():
            pdf.init_forms()
        for n in page_numbers(said, len(pdf)):
            page = pdf[n]
            scale = min(SHARP / 72, 6000 / max(page.get_size()))
            picture = page.render(scale=scale).to_pil().convert("RGB")
            yield n + 1, _bytes(picture, "PNG" if to == "png" else "JPEG", 90)
        pdf.close()


_LEVELS = ((200, 82), (150, 75), (120, 65), (96, 55), (72, 45))  # dots per inch, JPEG quality


def _pictures(pages: list) -> list[tuple]:
    """(page, picture, its bytes in the file) for the pictures that can be packed again."""
    import pypdfium2.raw as raw

    found, seen = [], {}
    for page in pages:
        for picture in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=1):
            data = bytes(picture.get_data())
            key = hash(data)
            seen[key] = seen.get(key, 0) + 1
            if len(data) < 10_000 or picture.get_filters()[-1:] in (["JBIG2Decode"],
                                                                    ["CCITTFaxDecode"]):
                continue  # small, or black and white, which is packed better than a JPEG
            drawn = picture.get_bitmap(render=True, scale_to_original=False).to_pil()
            if drawn.mode == "RGBA":
                w, h = drawn.size
                middle = drawn.crop((w // 20, h // 20, w - w // 20, h - h // 20))
                if middle.getextrema()[3][0] < 255:
                    continue  # partly transparent: a JPEG cannot be
            found.append((page, picture, len(data), key))
    # a logo that is stored once for all pages would be stored once for each
    return [(page, picture, size) for page, picture, size, key in found if seen[key] == 1]


def _as_shown(picture) -> tuple:
    """(the picture, how many inches its long side has on the page)"""
    left, bottom, right, top = picture.get_bounds()
    im = picture.get_bitmap().to_pil()
    return im.convert("L" if im.mode in ("L", "1") else "RGB"), max(right - left, top - bottom) / 72


def _tight(im, inches: float, level: tuple[int, int]) -> bytes:
    dots, quality = level
    by = dots * inches / max(im.size)
    return _bytes(_smaller(im, by) if by < 1 else im, quality=quality)


def _packed(source: Path | bytes, level: tuple[int, int], cancelled: Callable[[], bool]) -> bytes:
    from concurrent.futures import ThreadPoolExecutor

    with _PDFIUM, ThreadPoolExecutor(AT_ONCE) as pool:
        pdf = _open(source)
        pages = list(pdf)
        todo, changed = _pictures(pages), {}
        for start in range(0, 0 if cancelled() else len(todo), AT_ONCE):
            some = todo[start:start + AT_ONCE]
            new = [pool.submit(_tight, *_as_shown(picture), level) for _, picture, _ in some]
            for (page, picture, size), data in zip(some, new, strict=True):
                if len(data := data.result()) < size:
                    picture.load_jpeg(io.BytesIO(data), pages=[page])
                    changed[id(page)] = page
        for page in changed.values():
            page.gen_content()
        data = _saved(pdf)
        pdf.close()
        return data


def _same_look(one: Path | bytes, two: bytes) -> bool:
    """Draw both, page by page, and compare them: packed pictures, and nothing else changed."""
    from PIL import ImageChops, ImageFilter, ImageStat

    with _PDFIUM:
        pdfs = [_open(one), _open(two)]
        count = len(pdfs[0])
        same = count == len(pdfs[1])
        for n in range(0, count if same else 0, max(1, count // 60)):
            small = [pdf[n].render(scale=300 / max(pdf[n].get_size())).to_pil().convert("L")
                     for pdf in pdfs]
            off = ImageChops.difference(*small).filter(ImageFilter.BoxBlur(3))
            if ImageStat.Stat(off).mean[0] > 6 or off.getextrema()[1] > 60:
                same = False
                break
        for pdf in pdfs:
            pdf.close()
        return same


def shrink(source: Path | bytes, limit: int, name: str = "",
           cancelled: Callable[[], bool] = lambda: False) -> bytes:
    """The PDF with its pictures packed tighter, at most ``limit`` bytes; the text stays text."""
    name = name or source.name
    with _PDFIUM:
        pdf = _open(source)
        data = _saved(pdf)
        if len(data) > limit:  # a few pictures show how small all of them will get
            pages = list(pdf)
            todo = _pictures(pages)
            rest = len(data) - sum(size for *_, size in todo)
            some = [(*_as_shown(picture), size)
                    for _, picture, size in todo[::max(1, len(todo) // 4)]]
            before = sum(size for *_, size in some) or 1
        pdf.close()
    if len(data) <= limit:
        return data
    if not todo or rest > limit:
        raise Cannot(f"{name} cannot get smaller than about {shown(rest)}: it is mostly text, and "
                     "only pictures can be packed tighter")
    for level in _LEVELS:
        after = sum(min(len(_tight(im, inches, level)), size) for im, inches, size in some)
        if level != _LEVELS[-1] and rest + (len(data) - rest) * after / before > limit:
            continue
        small = _packed(source, level, cancelled)
        if len(small) <= limit:
            if not _same_look(source, small):
                raise Cannot(f"{name} has pictures that would look different, so I left it alone")
            return small
    raise Cannot(f"{name} cannot get smaller than about {shown(len(small))} and stay readable")
