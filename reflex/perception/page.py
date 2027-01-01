"""
Web pages (CSE499B): a page in Reflex's own browser, offered to rung R2 like a
desktop window - a list of controls to read, and clicks and typing on them.

The browser is Playwright's Chromium with an empty profile (none of your logins),
open for one request only, with downloads refused. Not covered: password and file
fields, frames, shadow DOM, and pressing Enter.

Page text is untrusted data, and the page can change at any moment: each control
is read again right before it is used.
"""

from __future__ import annotations

import re
import urllib.parse
from typing import Any

from reflex.adapters.base import NotSupported
from reflex.core.schemas import Step
from reflex.tools.web import full_address

INSTALL = ('Web page actions need Playwright: pip install -e ".[web]" and then '
           "playwright install chromium")

# An address counts only with http(s)://, www. or a common ending, so that
# "report.docx" and "setup.py" stay file names.
_ADDRESS = re.compile(
    r"(?<![\w@./\\-])"
    r"(?:https?://[^\s\"'<>]+"
    # this computer or a device at home: only with a port or a page, "10.0.0.5" may be a version
    r"|(?:localhost|\d{1,3}(?:\.\d{1,3}){3})(?::\d+(?:/[^\s\"'<>]*)?|/[^\s\"'<>]*)"
    r"|(?:www\.[\w-]+|[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|edu|gov|io|dev|bd|uk|in))"
    r"(?![\w@.-]*[\w@])(?:/[^\s\"'<>]*)?)",
    re.IGNORECASE)
# It is a place to go only at the start or after such a word: "type ASP.NET in Notepad" is not.
_PLACE = re.compile(r"(?:^|\b(?:on|at|to|open|visit|website|site)(?:\s+the)?)\s*$", re.IGNORECASE)
_NEGATED = re.compile(r"\b(?:don['’]?t|do not|without|never)\b[^,.;]*", re.IGNORECASE)
_ACTION = re.compile(r"\b(?:click|press|tap|fill|type(?!\s+of\b)|tick|untick|select|choose|"
                     r"search(?!\s+(?:engine|results?)))\b",
                     re.IGNORECASE)


def address_to_act_on(request: str) -> str | None:
    """The website a request wants clicked or typed on, if it names one.

    Decided in code from the user's own words, never by the model or a page.
    """
    found = next((m for m in _ADDRESS.finditer(request) if _PLACE.search(request[:m.start()])),
                 None)
    if found is None or not _ACTION.search(request.replace(found[0], " ")):
        return None
    url = found[0].rstrip(".,;:!?)")
    return full_address(url)


def without_address(request: str) -> str:
    """The request as it reads on the page itself: a small model types the address otherwise."""
    return _ADDRESS.sub("the website", request, count=1)


# What people say to have a page opened, and nothing more.
_OPENING = set("open go goto to visit show me launch load navigate browse pull bring up please "
               "the a this page pages website site web address link url in on at my your browser "
               "chrome chromium firefox edge default and can could would you i want need like "
               "see look take view display get for us now quickly new tab window it just thanks "
               "thank".split())


def page_left_alone(request: str, steps: list[Step]) -> str | None:
    """The address of a page that the plan only opens, though the request says more than that,
    or only reads, though it says to search there."""
    if len(steps) != 1 or not (steps[0].tool == "web.open_url" or steps[0].tool == "web.read"
                               and re.search(r"\b(search|look)\b.{0,15}?\bfor\b", request, re.I)):
        return None
    words = re.findall(r"[a-z]{2,}", _ADDRESS.sub(" ", request).lower())
    return steps[0].args["url"] if set(words) - _OPENING else None


# Buttons that send or commit something. The model likes to add one after filling a form.
_SENDS = re.compile(r"\b(submit|send|post|publish|pay|buy|order|purchase|check ?out|subscribe|"
                    r"register|sign ?up|book|donate|delete|remove|confirm|apply)\b", re.IGNORECASE)


def sends_unasked(request: str, control: str) -> bool:
    """Would this button send something the request never mentioned?"""
    words = {w.lower() for w in _SENDS.findall(control)}
    # "/apply" in the address and "don't submit" are not the user asking for it
    asked = _NEGATED.sub(" ", _ADDRESS.sub(" ", request)).lower()
    return (bool(words) and control.lower() not in asked
            and not re.search(r"\b(submit|send)\b", asked)
            and not any(re.search(rf"\b{w}\b", asked) for w in words))


def _host(url: str) -> str:
    return (urllib.parse.urlparse(url).hostname or "").removeprefix("www.")


# What a control is called, what kind it is and its state. null: not offered.
_DESCRIBE = """el => {
  const tag = el.tagName.toLowerCase();
  const type = (el.getAttribute('type') || '').toLowerCase();
  const aria = el.getAttribute('role');
  const box = el.getBoundingClientRect();
  if (!el.isConnected || !box.width || !box.height || el.disabled
      || getComputedStyle(el).visibility === 'hidden') return null;
  if (tag === 'input' && ['password', 'hidden', 'file'].includes(type)) return null;
  if (/(^| )(cc-|one-time-code|current-password|new-password)/
      .test(el.getAttribute('autocomplete') || '')) return null;
  let role = 'Button';
  if (type === 'checkbox' || aria === 'checkbox' || aria === 'switch') role = 'CheckBox';
  else if (type === 'radio' || aria === 'radio') role = 'RadioButton';
  else if (tag === 'a' || aria === 'link') role = 'Hyperlink';
  else if (tag === 'select') role = 'ComboBox';
  else if (tag === 'textarea'
           || (tag === 'input' && !['submit', 'button', 'reset', 'image'].includes(type)))
    role = 'Edit';
  else if (aria === 'tab') role = 'TabItem';
  else if (aria === 'menuitem') role = 'MenuItem';
  const clean = s => (s || '').replace(/\\s+/g, ' ').trim().slice(0, 80);
  const field = role === 'Edit' || role === 'ComboBox';
  let label = el.labels && el.labels[0] ? el.labels[0].innerText : '';
  if (tag === 'select' && el.labels && el.labels[0]) {
    const copy = el.labels[0].cloneNode(true);
    copy.querySelectorAll('select').forEach(s => s.remove());
    label = copy.textContent;
  }
  const name = clean(el.getAttribute('aria-label')) || clean(label)
    || clean(field ? '' : el.innerText) || clean(el.getAttribute('placeholder'))
    || clean(tag === 'input' && role === 'Button' ? el.value : '')
    || clean(el.getAttribute('title')) || clean(el.getAttribute('name'))
    || clean(el.querySelector('img') ? el.querySelector('img').alt : '');
  if (!name) return null;
  const out = {role, name, href: tag === 'a' ? el.href : ''};
  if (role === 'CheckBox' || role === 'RadioButton')
    out.on = 'checked' in el ? el.checked : el.getAttribute('aria-checked') === 'true';
  if (tag === 'select') {
    out.value = el.selectedOptions[0] ? clean(el.selectedOptions[0].text) : '';
    out.name += ' ' + clean([...el.options].map(o => o.text).join(' '));
  } else if (role === 'Edit') {
    out.value = clean(el.value);
    out.editable = !el.readOnly;  // else the model is not told that an empty field is one
  }
  return out;
}"""
_SELECTOR = ("a[href],button,input,textarea,select,summary,[role=button],[role=link],"
             "[role=checkbox],[role=radio],[role=switch],[role=tab],[role=menuitem]")


class WebPage:
    """One browser with one page. Offers ``a11y_tree`` and ``ui_act`` like an adapter.

    Playwright objects only work on the thread that made them, so every call
    goes through a thread of this object's own.
    """

    def __init__(self, url: str, headless: bool = False):
        from concurrent.futures import ThreadPoolExecutor

        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="browser")
        self._playwright = self._browser = self._page = None
        self._nodes: dict[str, Any] = {}
        self._seen = ""  # the address the controls were read from
        try:
            self._call(self._open, url, headless)
        except NotSupported:
            self.close()
            raise

    def _call(self, fn, *args):
        def guarded():
            try:
                return fn(*args)
            except NotSupported:
                raise
            except ImportError as exc:
                raise NotSupported(INSTALL) from exc
            except Exception as exc:  # Playwright's errors are long: the first line says it
                if "playwright install" in str(exc):
                    raise NotSupported(INSTALL) from exc
                raise NotSupported(f"Browser: {str(exc).strip().splitlines()[0][:200]}") from exc

        return self._worker.submit(guarded).result()

    def _open(self, url: str, headless: bool) -> None:
        from playwright.sync_api import sync_playwright

        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(headless=headless)
        context = self._browser.new_context(accept_downloads=False)
        context.set_default_timeout(10_000)
        self._page = context.new_page()
        context.on("page", lambda page: setattr(self, "_page", page))  # a link's new tab
        self._page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        # the address asked for, and where it sent us (x.com for twitter.com)
        self._sites = {_host(url), _host(self._page.url)}
        self._start = self._page.url

    def _on_site(self, url: str) -> bool:
        host = _host(url)
        return url.startswith(("http://", "https://")) and any(
            host == site or host.endswith("." + site) for site in self._sites)

    def _settle(self) -> None:
        self._page.wait_for_timeout(500)  # a click's navigation starts a moment later
        self._page.wait_for_load_state("domcontentloaded")

    def _must_be_on_site(self) -> str:
        if not self._on_site(self._page.url):
            where = _host(self._page.url) or self._page.url[:60]
            raise NotSupported(f"The page moved to {where}, which is not the site you named, "
                               "so I stopped.")
        return _host(self._page.url)

    def a11y_tree(self, request: str, max_nodes: int = 150) -> dict[str, Any]:
        return self._call(self._snapshot, request, max_nodes)

    def _snapshot(self, request: str, max_nodes: int) -> dict[str, Any]:
        self._settle()
        site = self._must_be_on_site()
        self._seen = self._page.url
        found = self._page.evaluate_handle(
            "selector => [...document.querySelectorAll(selector)]", _SELECTOR)
        infos = found.evaluate(f"nodes => nodes.map({_DESCRIBE})")
        nodes = found.get_properties()
        asked = request.lower()
        # fields, buttons and anything the request names before the many other links
        usable = [i for i, info in enumerate(infos) if info]
        keep = sorted(sorted(usable, key=lambda i: (
            infos[i]["name"].lower() not in asked, infos[i]["role"] == "Hyperlink"))[:max_nodes])
        elements, self._nodes = [], {}
        for n, i in enumerate(keep, start=1):
            element = {"id": f"e{n}", **infos[i]}
            href = element["href"]
            element["safe"] = element["role"] == "Hyperlink" and self._on_site(href)
            elements.append(element)
            self._nodes[element["id"]] = nodes[str(i)].as_element()
        return {"handle": self, "window": self._page.title()[:100] or site, "site": site,
                "pid": None, "elements": elements}

    def ui_act(self, handle: Any, element: dict, action: str, value: Any = None) -> dict:
        return self._call(self._act, element, action, value)

    def _act(self, element: dict, action: str, value: Any) -> dict:
        if self._page.url != self._seen:  # an earlier step left the page these ids belong to
            return {"moved": True}
        self._must_be_on_site()
        node = self._nodes[element["id"]]
        now = node.evaluate(_DESCRIBE)
        if now is None or any(now[k] != element[k] for k in ("role", "name", "href")):
            raise NotSupported(f"'{element['name']}' changed on the page, so I left it alone.")
        if action == "set_text":
            if now["role"] == "ComboBox":
                node.select_option(label=str(value))
            elif now["role"] == "Edit":
                node.fill(str(value))
            else:
                raise NotSupported(f"'{element['name']}' does not accept text.")
            after = node.evaluate(_DESCRIBE)["value"]
            return {"before": now["value"], "after": after,
                    "checked": after == " ".join(str(value).split())[:80]}
        if "on" in now:
            if now["on"] == bool(value):
                return {"before": now["on"], "after": now["on"], "checked": True, "pressed": False}
            node.click()
            after = node.evaluate(_DESCRIBE)["on"]
            return {"before": now["on"], "after": after, "checked": after == bool(value)}
        node.click()
        self._settle()
        return {"before": "", "after": "", "checked": None}

    def summary(self) -> str:
        """Where the page ended up and how its text starts (untrusted, for the user only)."""
        def read() -> str:
            self._settle()
            text = " ".join(self._page.inner_text("body").split())
            title = self._page.title()[:100] or _host(self._page.url)
            return f"'{title}' ({self._page.url[:200]}): {text[:500]}"

        return self._call(read)

    def moved_to(self) -> str | None:
        """The address that a click or a search led to, if it is not the first one any more."""
        url = self._call(lambda: self._page.url)
        return url if url != self._start else None

    def run_js(self, script: str) -> Any:
        """Tests only: change the page under Reflex's feet."""
        return self._call(lambda: self._page.evaluate(script))

    def close(self) -> None:
        def stop() -> None:
            if self._browser:
                self._browser.close()
            if self._playwright:
                self._playwright.stop()

        try:
            self._worker.submit(stop).result(timeout=20)
        except Exception:  # closing must never hide the task's own result
            pass
        self._worker.shutdown(wait=False)
