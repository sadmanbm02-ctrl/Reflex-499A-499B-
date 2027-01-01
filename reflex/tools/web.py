"""
Web tools: open a page or search in the default browser, and (CSE499B) read a
page's text and links or download a file. Standard library only.

Everything fetched is untrusted data: it is returned as tool output and never
treated as an instruction (see safety/scope.py).
"""

from __future__ import annotations

import re
import shutil
import urllib.parse
import uuid
from html.parser import HTMLParser
from pathlib import Path

from pydantic import BaseModel, Field

from reflex.core.context import Cancelled
from reflex.core.schemas import Risk, ToolResult
from reflex.tools.registry import register


def full_address(url: str) -> str:
    """The address with http(s):// in front. Like a browser: plain http for this computer and
    for bare IP addresses, which seldom have a certificate."""
    if "://" in url:
        return url
    host = urllib.parse.urlsplit("//" + url).hostname or ""
    bare = host == "localhost" or ":" in host or re.fullmatch(r"[\d.]+", host)
    return ("http://" if bare else "https://") + url


class UrlArgs(BaseModel):
    url: str = Field(description="Web address")


@register("web.open_url", "Open a web page in the default browser.", UrlArgs, outputs=["url"])
def open_url(args: UrlArgs, ctx) -> ToolResult:
    url = full_address(args.url)
    if not url.startswith(("http://", "https://")):
        return ToolResult(ok=False, message="Only http(s) links can be opened")
    ctx.adapter.open_url(url)
    return ToolResult(output={"url": url}, message=f"opened {url}")


class SearchArgs(BaseModel):
    query: str = Field(description="What to search for")


@register("web.search", "Search the web in the default browser.", SearchArgs, outputs=["url"])
def web_search(args: SearchArgs, ctx) -> ToolResult:
    url = "https://duckduckgo.com/?q=" + urllib.parse.quote_plus(args.query)
    ctx.adapter.open_url(url)
    return ToolResult(output={"url": url}, message=f"searched for '{args.query}'")



PAGE_BYTES = 3 * 1024 * 1024  # how much of a page is read
TEXT_CHARS = 6000  # how much text is handed on


def _open(url: str):
    """Open an http(s) URL; urllib itself refuses redirects to file:."""
    url = full_address(url)
    if not url.startswith(("http://", "https://")):
        raise ValueError("Only http(s) addresses are allowed")
    import urllib.request  # 40 ms, only for requests that go online

    request = urllib.request.Request(url, headers={"User-Agent": "reflex-desktop"})
    return urllib.request.urlopen(request, timeout=30)


class _Page(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template"}

    def __init__(self) -> None:
        super().__init__()
        self.title, self.text, self.links = "", [], []
        self._skip, self._in_title, self._href = 0, False, None

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "a":
            self._href = dict(attrs).get("href")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag == "title":
            self._in_title = False
        elif tag == "a":
            self._href = None

    def handle_data(self, data):
        data = " ".join(data.split())
        if not data or self._skip:
            return
        if self._in_title:
            self.title += data
            return
        self.text.append(data)
        if self._href and not self._href.startswith(("#", "javascript:", "mailto:")):
            self.links.append({"text": data[:80], "url": self._href})


@register("web.read", "Fetch a web page and return its title, text and links (no browser).",
          UrlArgs, outputs=["title", "text", "links", "url"])
def read_page(args: UrlArgs, ctx) -> ToolResult:
    with _open(args.url) as response:
        kind = response.headers.get_content_type()
        if not kind.startswith("text/") and "json" not in kind and "xml" not in kind:
            return ToolResult(ok=False, message=f"Not a text page ({kind}); use web.download")
        charset = response.headers.get_content_charset() or "utf-8"
        raw = response.read(PAGE_BYTES).decode(charset, errors="replace")
        final = response.geturl()
    if kind == "text/html":
        page = _Page()
        page.feed(raw)
        title, text = page.title, "\n".join(page.text)
        links = [{"text": x["text"], "url": urllib.parse.urljoin(final, x["url"])}
                 for x in page.links[:60]]
    else:
        title, text, links = "", raw, []
    text = text[:TEXT_CHARS]
    preview = " ".join(text.split())[:300]
    return ToolResult(output={"title": title, "text": text, "links": links, "url": final},
                      message=f"{title or final}: {preview}")


class DownloadArgs(BaseModel):
    url: str = Field(description="Direct address of the file")
    folder: str = Field(default="~/Downloads", description="Where to save it")
    name: str | None = Field(default=None, description="File name (optional)")


def safe_name(name: str) -> str:
    """A server-supplied file name reduced to one harmless path component."""
    name = name.replace("\\", "/").split("/")[-1]  # not Path(): "x:y" is a drive on Windows
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")[:150]
    reserved = re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name)
    return f"_{name}" if reserved else name or "download"


def park(path: Path, ctx, copy: bool = False) -> None:
    """Undo for something Reflex created or changed: move (or copy) it to the recoverable trash."""
    if path.exists():
        bin_dir = ctx.config.trash_dir / uuid.uuid4().hex[:12]
        bin_dir.mkdir(parents=True, exist_ok=True)
        (shutil.copy2 if copy else shutil.move)(str(path), str(bin_dir / path.name))


def _verify_download(args, result, ctx) -> bool:
    return Path(result.output["path"]).stat().st_size == result.output["bytes"]


def _undo_download(inverse: dict, ctx) -> None:
    park(Path(inverse["path"]), ctx)


@register("web.download", "Download a file from a web address (never runs it).", DownloadArgs,
          risk=Risk.CONFIRM, verify=_verify_download, undo=_undo_download,
          outputs=["path", "bytes"])
def download(args: DownloadArgs, ctx) -> ToolResult:
    folder = ctx.resolve(args.folder)
    folder.mkdir(parents=True, exist_ok=True)
    limit = ctx.config.max_download_mb * 1024 * 1024
    with _open(args.url) as response:
        url_name = urllib.parse.unquote(urllib.parse.urlparse(response.geturl()).path)
        name = safe_name(args.name or response.headers.get_filename() or url_name)
        total = int(response.headers.get("Content-Length") or 0)
        if total > limit or total > shutil.disk_usage(folder).free:
            return ToolResult(ok=False, message=f"Too large: {total / 1e6:.0f} MB")
        target, n = folder / name, 1
        while target.exists():
            target, n = folder / f"{Path(name).stem} ({n}){Path(name).suffix}", n + 1
        part = folder / f".{uuid.uuid4().hex[:8]}.part"
        done, shown = 0, 0
        try:
            with part.open("wb") as out:
                while chunk := response.read(256 * 1024):
                    if ctx.cancelled():
                        raise Cancelled()
                    done += len(chunk)
                    if done > limit:
                        return ToolResult(ok=False, message="Stopped: file exceeds the size limit")
                    out.write(chunk)
                    if done - shown >= 5 * 1024 * 1024:
                        shown = done
                        of = f" of {total / 1e6:.0f} MB" if total else " MB"
                        ctx.progress(f"downloading {name}: {done / 1e6:.0f}{of}")
            if total and done != total:
                return ToolResult(ok=False, message="The download was cut off")
            part.rename(target)
        finally:
            part.unlink(missing_ok=True)
    return ToolResult(output={"path": str(target), "bytes": done},
                      inverse={"path": str(target)},
                      message=f"saved {ctx.pretty(target)} ({done / 1e6:.1f} MB)")
