"""
Tools that the planner hears of only when a request needs them (``Tool.when``).

Two new tools in the prompt changed the plans of 20 of 120 requests that had nothing to do with
them. So every other request keeps the instructions and the grammar of version 1.0.1.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import reflex.tools  # noqa: F401  (registers the tools)
from reflex.llm.client import LLMResponse
from reflex.llm.grammar import plan_schema
from reflex.tools.registry import special_tools

ROOT = Path(__file__).resolve().parents[1]
TABLE = "Read the receipts in my downloads into an Excel table with shop, date and total"

# sha256 of the instructions, the plan grammar and the grammar for questions of tag v1.0.1
MEASURED = {
    "windows": ["b8b2a422301a", "7c21d33d1ff9", "be8a175ec4c0"],
    "linux": ["f6c0a0cc0368", "407aa416bcc9", "be8a175ec4c0"],
}
HASHES = """
import hashlib, json, reflex.tools
from reflex.core.planner import build_system_prompt
from reflex.llm.grammar import plan_schema
short = lambda text: hashlib.sha256(text.encode()).hexdigest()[:12]
print(json.dumps({os: [short(build_system_prompt("prompts/planner.md", os)),
                       short(json.dumps(plan_schema(os))),
                       short(json.dumps(plan_schema(os, reads=True)))]
                  for os in ("windows", "linux")}))
"""


def test_the_planner_still_has_the_instructions_that_were_measured():
    """If this fails on purpose, the benchmark has to run again before its score is quoted."""
    out = subprocess.run([sys.executable, "-c", HASHES], cwd=ROOT, capture_output=True,
                         text=True, timeout=60)  # its own process: no forged tool is in there
    assert json.loads(out.stdout) == MEASURED, out.stderr


def test_no_request_of_the_benchmark_gets_a_special_tool():
    files = [yaml.safe_load(f.read_text(encoding="utf-8"))
             for f in (ROOT / "bench" / "tasks").glob("*/*.yaml")]
    tasks = [t for f in files for t in (f if isinstance(f, list) else [f])]
    requests = {t["request"] for t in tasks if isinstance(t.get("request"), str)}
    assert len(requests) > 100
    assert [r for r in requests if special_tools(r, "windows") or special_tools(r, "linux")] == []


@pytest.mark.parametrize("request_", [
    TABLE,
    "put my receipts into a spreadsheet",
    "Turn the invoices in Downloads into a CSV with number, date and amount",
    "How much did I spend? Add up the receipts in my downloads",
    "Collect the business cards in Pictures in a table with name, phone and email",
    "Create a table from the PDFs in the folder bank statements",
    "Put the data from these documents into Excel",
    "I need a spreadsheet of my receipts",
    "Excel table of the scans in Downloads, please",
    "Extract the totals from my bills",
])
def test_papers_and_a_table_bring_the_table_tool(request_):
    assert special_tools(request_, "windows") == ("files.to_table",)


@pytest.mark.parametrize("request_", [
    "Move the PDFs from Downloads to Documents",
    "How many columns does sales.csv in Documents have?",
    "Put the Excel files into my Pictures folder",
    "Open the Documents folder and find the spreadsheet",
    "Delete the invoice",
    "Make a table of the files in Downloads",
    "Copy the invoices spreadsheet in Downloads to the Desktop",
    "Open the receipts table on my desktop",
    "Email me the invoice sheet",
    "Extract the invoices from invoices.zip",
    "Open the receipts in Excel",
    "Turn off the Wi-Fi, I do not need it",
    "Open the page example.com, the connection is not secure but that is fine",
    "Play slow music",
    "Turn on dark mode",
])
def test_a_folder_name_or_a_table_that_is_there_is_not_enough(request_):
    assert special_tools(request_, "windows") == ()


@pytest.mark.parametrize("request_", [
    "There is no sound since the update, look at it and then open my mail",
    "Check my wifi and then open the browser",
    "why does the internet die every evening",
    "my laptop hangs all the time, what can I close",
])
def test_trouble_with_more_in_the_sentence_brings_the_check(request_):
    assert special_tools(request_, "linux") == ("pc.check",)


def test_a_long_request_is_looked_at_quickly():
    from time import perf_counter

    start = perf_counter()
    special_tools("slow receipt " + "a " * 20_000, "windows")
    assert perf_counter() - start < 0.5


@pytest.mark.parametrize("local", [True, False])
def test_only_that_request_hears_of_the_tool(agent, monkeypatch, local):
    sent = []

    def model(system, user, schema=None):
        sent.append((system, user, schema))
        return LLMResponse('{"steps": [], "needs": "unsupported", "reason": "x"}', "x", "x")
    os_name = agent.ctx.os_name
    monkeypatch.setattr(agent.planner, "_schema", plan_schema(os_name) if local else None)
    monkeypatch.setattr(agent.planner.client, "complete", model)
    agent.planner.plan(TABLE, {})
    agent.planner.plan("Move the notes to Documents", {})
    (first, asked, grammar), (second, other, ordinary) = sent
    assert first == second == agent.planner.system_prompt()
    assert '"name":"files.to_table"' in asked and "files.to_table" not in first + other
    assert ordinary is (plan_schema(os_name) if local else None)
    if local:
        tools = [s["properties"]["tool"]["const"]
                 for s in grammar["anyOf"][0]["properties"]["steps"]["items"]["anyOf"]]
        assert tools[-1] == "files.to_table"
