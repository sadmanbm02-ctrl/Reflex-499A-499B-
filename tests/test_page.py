"""
Page actions (CSE499B): click and type on a web page in Reflex's own browser.

The model's choices are scripted; the browser, the pages and the server are real.
Skipped where Playwright or its Chromium is not installed.
"""

from __future__ import annotations

import functools
import http.server
import threading
from types import SimpleNamespace

import pytest

from reflex.adapters.base import NotSupported
from reflex.cli.display import Display
from reflex.cli.main import make_confirm
from reflex.core.planner import GroundOutcome, _control_line, _ui_steps
from reflex.core.schemas import EpisodeResult, Plan, Step
from reflex.llm.grammar import ui_schema
from reflex.perception.page import (
    WebPage,
    address_to_act_on,
    page_left_alone,
    sends_unasked,
)
from reflex.safety.policy import Decision, Risk

INDEX = """<title>Town finder</title>
<label>City <input id="city" name="city"></label>
<label>Password <input type="password" name="pw"></label>
<input type="file" name="upload">
<label>Size <select><option>Small</option><option>Large</option></select></label>
<label><input type="checkbox"> Bacon</label>
<button onclick="out.textContent = 'Results for ' + city.value">Search</button>
<button onclick="out.textContent = 'Order sent'">Submit order</button>
<button onclick="location.href = 'more.html'">Go on</button>
<p id="out">Nothing yet</p>
<a href="more.html">More information</a>
<a href="http://localhost:PORT/more.html">Elsewhere</a>
"""
MORE = "<title>More</title><h1>Opening hours are 9 to 5</h1><a href='index.html'>Back</a>"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    root = tmp_path_factory.mktemp("site")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
    port = httpd.server_address[1]
    (root / "index.html").write_text(INDEX.replace("PORT", str(port)), encoding="utf-8")
    (root / "more.html").write_text(MORE, encoding="utf-8")
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/index.html"
    try:
        WebPage(url, headless=True).close()
    except NotSupported as exc:
        httpd.shutdown()
        pytest.skip(str(exc))
    yield url
    httpd.shutdown()


@pytest.fixture
def web(make_agent):
    """An agent whose Confirm questions are recorded and approved."""
    asked = []

    def confirm(step, decision):
        asked.append(decision.effect)
        return True

    agent = make_agent(confirm=confirm, web_headless=True)
    agent.llm.provider = "ollama"  # never called: the tests script the answers
    agent.asked = asked
    return agent


def script(agent, *rounds):
    """The model's answers by control name: (actions, done) for each look at the page."""
    answers = iter(rounds)

    def ground(request, snapshot, done):
        actions, finished = next(answers)
        ids = {e["name"]: e["id"] for e in snapshot["elements"]}
        actions = [{**a, "element": ids[a["element"]]} for a in actions]
        return GroundOutcome(_ui_steps(actions, snapshot, request), finished, None)

    agent.planner.ground = ground


def click(name, **extra):
    return {"do": "click", "element": name, **extra}


def type_in(name, text):
    return {"do": "set_text", "element": name, "text": text}


@pytest.mark.parametrize("request_, address", [
    ("go to wikipedia.org, type Dhaka in the search box and press Search",
     "https://wikipedia.org"),
    ("on example.com click More information.", "https://example.com"),
    ("fill the name field on https://httpbin.org/forms/post with Sadman",
     "https://httpbin.org/forms/post"),
    ("tick the bacon box at www.northsouth.edu/apply?x=1", "https://www.northsouth.edu/apply?x=1"),
    # not page actions
    ("open wikipedia.org", None),
    ("read example.com", None),
    ("download the file at https://example.com/a.pdf into Documents", None),
    ("make line 1 bold in report.docx", None),
    ("open notes.txt and type hello", None),
    ("select the file setup.py in Documents", None),
    ("type a mail to bob@example.com", None),
    ("what type of site is example.com", None),
    ("click Save in Word", None),
    ("type ASP.NET in Notepad", None),
    ("select logo.ai in Pictures", None),
    ("type example.com in the search box on duckduckgo.com", "https://duckduckgo.com"),
    ("Open 127.0.0.1:8123/course.html and click Back", "http://127.0.0.1:8123/course.html"),
    ("On localhost:3000 search for history", "http://localhost:3000"),
    ("Search for the version 10.0.0.5 and select it", None),
    ("On example.com open the search results", None),
])
def test_only_a_named_website_with_an_action_word_is_a_page_action(request_, address):
    assert address_to_act_on(request_) == address


def test_no_request_in_the_measured_sets_is_taken_for_a_page_action():
    from bench import plan_validity
    from bench.run import load_tasks

    requests = [r[0] if isinstance(r, tuple) else r for name in dir(plan_validity)
                if name.isupper() and isinstance(getattr(plan_validity, name), list)
                for r in getattr(plan_validity, name)]
    requests += [t["request"] for suite in ("dev", "safety") for t in load_tasks(suite)]
    assert len(requests) > 60
    assert [r for r in requests if isinstance(r, str) and address_to_act_on(r)] == []


def test_type_and_press_on_a_page(web, site):
    script(web, ([type_in("City", "Dhaka"), click("Search")], True))
    res = web.handle(f"type Dhaka in the City box and press Search on {site}")
    assert res.success, res.message
    assert res.rung == "R2"
    assert [s.tool for s in res.steps] == ["page.set_text", "page.click"]
    assert "Results for Dhaka" in res.message
    assert len(web.asked) == 2 and all("127.0.0.1" in effect for effect in web.asked)
    assert web.ctx.adapter.state()["opened_urls"] == []  # still the same page: nothing to show


def test_a_choice_and_a_box_are_set_and_checked(web, site):
    script(web, ([type_in("Size Small Large", "Large"), click("Bacon", on=True)], True))
    res = web.handle(f"choose Large and tick Bacon on {site}")
    assert res.success, res.message
    assert "now on" in res.steps[1].message


def test_a_link_to_the_same_site_is_followed_without_asking(web, site):
    script(web, ([click("More information")], True))
    res = web.handle(f"click More information on {site}")
    assert res.success, res.message
    assert web.asked == []
    assert "Opening hours are 9 to 5" in res.message
    assert web.ctx.adapter.state()["opened_urls"] == [f"{site.rsplit('/', 1)[0]}/more.html"]


@pytest.mark.parametrize("request_, steps", [
    ("type Dhaka in the City box on {site}", ["page.set_text"]),
    ("type Dhaka in City and submit the order on {site}", ["page.set_text", "page.click"]),
])
def test_nothing_is_sent_unless_the_request_says_so(web, site, request_, steps):
    script(web, ([type_in("City", "Dhaka"), click("Submit order")], True))
    res = web.handle(request_.format(site=site))
    assert res.success, res.message
    assert [s.tool for s in res.steps] == steps
    sent = "page.click" in steps
    assert ("Order sent" in res.message) is sent
    assert any("left out" in w for w in res.warnings) is not sent


def test_nothing_planned_after_a_link_is_asked_before_the_next_look(web, site):
    script(web, ([click("More information"), click("Search")], True), ([], True))
    res = web.handle(f"click More information on {site}")
    assert res.success, res.message
    assert len(res.steps) == 1 and web.asked == []


def test_steps_planned_for_a_page_that_has_moved_on_wait_for_a_new_look(web, site):
    script(web, ([click("Go on"), click("Search")], True), ([], True))
    res = web.handle(f"click Go on on {site}")
    assert res.success, res.message
    assert "waits for a new look" in res.steps[1].message
    assert "Opening hours" in res.message


def test_a_field_is_only_typed_into_and_text_only_goes_into_fields():
    elements = [{"id": "e1", "role": "Edit", "name": "City"},
                {"id": "e2", "role": "Button", "name": "Search"}]
    shapes = ui_schema(elements, lines=False)["properties"]["actions"]["items"]["anyOf"]
    offered = {s["properties"]["do"]["const"]: s["properties"]["element"]["enum"] for s in shapes}
    assert offered == {"set_text": ["e1"], "click": ["e2"]}


def test_a_control_that_is_not_there_later_is_not_reported_as_done(web, site):
    script(web, ([click("More information")], False), ([], False))
    res = web.handle(f"click More information on {site} and then click Buy")
    assert not res.success
    assert "could not find" in res.message


@pytest.mark.parametrize("request_, control, unasked", [
    ("fill the name on https://example.com/apply", "Apply now", True),
    ("fill in the name but don't submit on example.com", "Submit order", True),
    ("fill in the name without sending it", "Send", True),
    ("fill the form and submit it", "Submit order", False),
    ("click Sign up on github.com", "Sign up", False),
    ("place the order", "Submit order", False),
    ("press Search", "Search", False),
])
def test_sends_unasked(request_, control, unasked):
    assert sends_unasked(request_, control) is unasked


def test_password_and_file_fields_are_not_offered(site):
    page = WebPage(site, headless=True)
    try:
        elements = page.a11y_tree("x", 150)["elements"]
    finally:
        page.close()
    names = [e["name"] for e in elements]
    assert "City" in names and "Password" not in names and "upload" not in names
    # without this mark the model said that there was nothing to search with
    assert "(text field, empty)" in _control_line(elements[names.index("City")])


def test_fields_and_buttons_survive_the_control_limit(site):
    page = WebPage(site, headless=True)
    try:
        roles = [e["role"] for e in page.a11y_tree("x", 4)["elements"]]
    finally:
        page.close()
    assert "Hyperlink" not in roles


def test_a_control_that_changes_after_the_yes_is_not_pressed(web, site):
    def confirm(step, decision):
        web.ctx.page.run_js("document.querySelector('button').textContent = 'Delete all'")
        return True

    web.executor.confirm = confirm
    script(web, ([click("Search")], True))
    res = web.handle(f"press Search on {site}")
    assert not res.success
    assert "changed" in res.message


def test_leaving_the_named_site_stops_the_task(web, site):
    script(web, ([click("Elsewhere")], False))
    res = web.handle(f"click Elsewhere on {site}")
    assert not res.success
    assert "not the site you named" in res.message
    assert len(web.asked) == 1  # a link to another site is asked about


def test_a_missing_control_never_falls_back_to_the_desktop(web, site, monkeypatch):
    monkeypatch.setattr(web, "_run_r3", lambda *a, **k: pytest.fail("looked at the desktop"))
    script(web, ([], False))
    res = web.handle(f"click Buy on {site}")
    assert res.status == "failed" and "could not find" in res.message
    assert web.ctx.page is None


def test_undo_says_a_web_page_cannot_be_undone(web, site):
    script(web, ([type_in("City", "Dhaka")], True))
    assert web.handle(f"type Dhaka in City on {site}").success
    res = web.handle("undo that")
    assert not res.success
    assert any("web page" in line for line in res.warnings)


def test_requests_from_different_threads(web, site):
    script(web, ([click("More information")], True), ([click("More information")], True))
    results = []
    for _ in range(2):
        t = threading.Thread(
            target=lambda: results.append(web.handle(f"click More information on {site}")))
        t.start()
        t.join(60)
    assert [r.success for r in results] == [True, True]


def test_yes_flag_does_not_press_buttons_on_pages(capsys):
    confirm = make_confirm(Display(color=False), auto_yes=True)
    decision = Decision(Risk.CONFIRM, "", "press 'Buy'")
    assert not confirm(Step(id="s1", tool="page.click", args={}), decision)


@pytest.mark.parametrize(("request_", "more"), [
    ("Open example.com", False),
    ("Could you please show me the web page example.com in my browser, thanks", False),
    ("Go to example.com and pick the second offer", True),
    ("Open the link \"Opening hours\" on example.com", True),
    ("Look up chemistry in the box of example.com", True),
])
def test_a_plan_that_only_opens_a_page_may_leave_something_out(request_, more):
    steps = [Step(id="s1", tool="web.open_url", args={"url": "https://example.com"})]
    assert page_left_alone(request_, steps) == ("https://example.com" if more else None)
    reads = [Step(id="s1", tool="web.read_page", args={"url": "https://example.com"})]
    assert page_left_alone(request_, reads) is None


@pytest.mark.parametrize("found", [True, False])
def test_a_page_is_only_opened_when_nothing_on_it_fits(agent, monkeypatch, found):
    plan = Plan(plan_id="p", steps=[
        Step(id="s1", tool="web.open_url", args={"url": "https://example.com"})])
    agent.planner.plan = lambda request, state: SimpleNamespace(
        plan=plan, response=None, dropped=[], error=None, refused=False)
    monkeypatch.setattr(agent, "_run_page", lambda request, *_: EpisodeResult(
        request=request, rung="R2", status="done" if found else "failed", message="x"))
    result = agent.handle("Go to example.com and pick the second offer")
    assert (result.status, result.rung) == ("done", "R2" if found else "R1")
    assert any("only opened the page" in w for w in result.warnings) != found
