"""
Web tools: open a page or search in the default browser (same code on both
systems). Page-level actions with Playwright arrive in CSE499B.
"""

from __future__ import annotations

import urllib.parse

from pydantic import BaseModel, Field

from reflex.core.schemas import ToolResult
from reflex.tools.registry import register


class UrlArgs(BaseModel):
    url: str = Field(description="Web address")


@register("web.open_url", "Open a web page in the default browser.", UrlArgs, outputs=["url"])
def open_url(args: UrlArgs, ctx) -> ToolResult:
    url = args.url if "://" in args.url else "https://" + args.url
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

