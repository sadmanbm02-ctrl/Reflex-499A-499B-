"""Receipts and other papers -> one checked row each (reflex/papers.py), with a pretend reader."""

import csv
import datetime as dt
import io
import math
import re
import threading
import time
import zipfile
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path

import pytest

from reflex import papers
from reflex.config import LLMConfig
from reflex.core.context import Cancelled
from reflex.core.schemas import Plan, Step
from reflex.llm.client import LLMClient, LLMResponse
from reflex.papers import (
    Paper,
    date,
    decimal_mark,
    files_in_table,
    judge,
    number,
    question,
    read_papers,
    total_check,
    write_table,
)


@pytest.mark.parametrize("text, mark, value", [
    ("45.000", None, "45000"),  # the point groups thousands ...
    ("45.000", ".", "45.000"),  # ... unless the same paper uses it before the cents
    ("45,500", None, "45500"), ("1.234,56", None, "1234.56"), ("1234.56", None, "1234.56"),
    ("1,234,567", None, "1234567"), ("12,34,567.00", None, "1234567.00"),
    ("Rp 1.100.000", None, "1100000"), ("1 234,50", None, "1234.50"),
    ("1'234.50", None, "1234.50"), ("0.750", ".", "0.750"),
    ("Rs.450.00", None, "450.00"), ("Tk. 450/-", None, "450"), ("$5.-", None, "5"),
    ("RM 12", None, "12"), ("৪৫০", None, "450"), ("10% 4.50", None, "4.50"),
    ("(5.00)", None, "-5.00"), ("2.00-", None, "-2.00"), ("-5.00", None, "-5.00"),
    ("$-3.20", None, "-3.20"), ("abc", None, None), (None, None, None)])
def test_amounts_are_read_as_printed(text, mark, value):
    assert number(text, mark) == (None if value is None else D(value))


@pytest.mark.parametrize("amounts, mark", [
    (["16,500", "45,500"], None), (["12.50"], "."), (["1.234,56"], ","), (["0.750", "1.250"], "."),
    (["1,234,567"], None), ([None, "23.000"], None), (["5%", "3,20"], ",")])
def test_the_paper_shows_which_sign_is_before_the_cents(amounts, mark):
    assert decimal_mark(amounts) == mark


@pytest.mark.parametrize("text, day, order", [
    ("2024-03-01", (2024, 3, 1), ""), ("2024/3/1 10:00", (2024, 3, 1), ""),
    ("25/12/2018 8:13:39 PM", (2018, 12, 25), "day"), ("12/25/24", (2024, 12, 25), "month"),
    ("03/04/2024", (2024, 4, 3), "unclear"), ("05/05/2024", (2024, 5, 5), ""),
    ("15 Mar 2024", (2024, 3, 15), ""), ("March 5th, 2024", (2024, 3, 5), ""),
    ("5-MAR-24", (2024, 3, 5), ""), ("1.3.24", (2024, 3, 1), "unclear"),
    ("31/12/96", (1996, 12, 31), "day"), ("1 Jun 30", (2030, 6, 1), ""),
    ("date: 07 08 2023", (2023, 8, 7), "unclear"), ("31/02/2024", None, ""),
    ("Dec 2024", None, "")])
def test_dates(text, day, order):
    assert date(text) == (dt.date(*day) if day else None, order)


def check(total, **amounts):
    good, words, _ = total_check(D(total), {
        k: [D(x) for x in ([v] if isinstance(v, str) else v)] for k, v in amounts.items()})
    return good, words


def test_the_total_is_compared_with_the_other_amounts():
    assert check("11.00", subtotal="10.00", tax="1.00") == (
        True, "total adds up (subtotal + tax)")
    assert check("10.00", item=["4.00", "6.00"], tax="0.57") == (
        True, "total adds up (2 items)"), "the tax is already inside the prices"
    for discount in ("1.00", "-1.00"):  # printed with or without the minus
        assert check("9.00", item=["4.00", "6.00"], discount=discount)[0]
    for taxes in (["0.50", "0.70"], ["1.20", "1.20"]):  # two taxes, or one printed twice
        assert check("11.20", subtotal="10.00", tax=taxes) == (
            True, "total adds up (subtotal + tax)")
    assert check("11.50", subtotal="10.00", service="0.50", other=["3", "1.00"]) == (
        True, "total adds up (subtotal + service + another amount)"), "a tax with a local name"
    assert check("45500", cash="50000", change="4500") == (True, "total fits cash - change")
    assert check("29.95", item=["9.99"] * 3) == (
        True, "total adds up (3 items, 0.02 rounded)"), "cash is rounded to five cents"
    assert check("30", item=["16.50", "13.25"])[0], "and to whole numbers"
    assert check("50000", subtotal="45455", tax="4546") == (
        True, "total adds up (subtotal + tax, 1 rounded)"), "or only the tax is"
    assert check("36651.71", item=["16955.63", "19696.09"]) == (
        True, "total adds up (2 items, 0.01 rounded)"), "or every line with its tax"
    for total, items in [("29.99", ["9.99"] * 3), ("29500", ["16500", "13001"]),
                         ("9.98", ["9.99"])]:
        assert check(total, item=items)[0] is False, "no shop rounds like this: a misread digit"


def test_what_proves_nothing_is_not_called_checked():
    assert check("10.00") == (None, "")
    assert check("10.00", subtotal="10.00") == (None, ""), "one number may be read twice"
    assert check("10.00", cash="10.00", other="10.00") == (None, "")


    assert check("0", cash="5.00", change="5.00") == (None, "")
    # paid exactly, and another amount on the paper says something else
    assert check("6.20", subtotal="8.20", tax="0.46", cash="6.20", change="0.00")[0] is False
    assert check("6.20", cash="6.20", change="0.00") == (True, "total fits cash - change")


def test_a_wrong_total_is_named_with_the_closest_sum():
    assert check("18.00", item=["4.00", "6.00"], subtotal="10.00", tax="1.00") == (
        False, "subtotal + tax makes 11.00, the total is 18.00")
    assert check("45000", item="45500")[0] is False, "one off is rounding, 500 is not"
    assert check("10.05", item="10.02") == (True, "total adds up (1 item, 0.03 rounded)")
    assert check("10.05", item="10.02", rounding="0.01") == (
        False, "1 item + rounding makes 10.03, the total is 10.05"), "a printed rounding is exact"


def got(**values):
    """An answer of the model: amounts are lines of the paper, anything else has its name."""
    lines = {"item", "other", *papers.PARTS}
    rows = [f"{x} {k}" for k, v in values.items() if k in lines
            for x in ([v] if isinstance(v, str) else v or [])]
    return {k: v for k, v in values.items() if k not in lines} | {papers.LINES: rows}


def judged(columns, **values):
    paper = Paper(papers.Path("a.jpg"))
    judge(paper, columns, got(**values))
    return list(paper.cells.values()), paper.check


def test_every_gap_and_every_wrong_kind_of_value_is_said():
    assert judged(["shop", "total", "deposit amount"], shop=" . ", total="see below",
                  **{"deposit amount": "2"}) == (
        [None, None, D(2)], "look at this: no shop found; no total found")
    assert judged(["fee"], fee="free") == (
        ["free"], "look at this: fee is not a number: free")
    assert judged(["vat number"], **{"vat number": "000123"})[0] == ["000123"], "not an amount"


def test_two_totals_on_one_paper():
    """Seen on a real receipt: below the total, "TOTAL ITEMS 7" was read as a total too."""
    assert judged(["total"], item=["4.00", "6.00"], total=["10.00", "7"]) == (
        [D("10.00")], "look at this: more than one total: 10.00, 7")
    assert judged(["total"], item=["4.00", "6.00"], discount="1.00", total=["10.00", "9.00"]) == (
        [D("9.00")], "checked: total adds up (2 items - discount)"), "the last one is the one"
    assert judged(["total"], item=["400.00", "600.00"], total=["1,000.00", "7", "0.00"]) == (
        [D("1000.00")], "checked: total adds up (2 items)"), "a count, and an empty tax table"
    assert judged(["total"], total=["19.98", "50.00"], change="30.02") == (
        [D("19.98")], "checked: total fits cash - change"), "the second is the total tendered"
    paper = Paper(Path("a.jpg"))  # 106.10 is the sum of the items too, so it was called checked
    judge(paper, ["total"], {papers.LINES: [
        "104.00 item", "2.10 item", "106.10 subtotal", "6.37 tax", "112.46 total", "120.00 cash",
        "7.54 change", "106.10 total", "6.37 tax"]})
    assert (paper.cells["total"], paper.check) == (
        D("112.46"), "checked: total adds up (2 items + tax, 0.01 rounded)")


def test_the_amount_really_paid_is_the_total_whatever_the_model_called_it():
    """All three seen on real receipts: the amount below the total got another name."""
    for name in ("subtotal", "other"):
        assert judged(["total"], item=["20.00", "13.92"], total="33.92", rounding="0.02",
                      **{name: "33.90"}) == (
            [D("33.90")], "checked: total adds up (2 items + rounding)")
    assert judged(["total"], total="20.00", tax="1.20", other="21.20", cash="50.00",
                  change="28.80") == ([D("21.20")], "checked: total fits cash - change")
    assert judged(["total"], other="33.90", item=["20.00", "13.92"], total="33.92",
                  rounding="0.02")[0] == [D("33.92")], "above the total it is something else"
    assert judged(["total"], item="80.91", total=["80.91", "80.90"], rounding="-0.01",
                  subtotal="80.91") == (
        [D("80.90")], "checked: total adds up (subtotal + rounding)"), "a tax table comes last"


def test_a_very_long_paper_says_that_it_was_cut():
    assert "too long: only its first 150 amounts were read" in judged(
        ["total"], item=["1.00"] * papers.ROWS)[1]


def test_a_price_after_its_discount_is_not_another_item(tmp_path):
    """Polish shops print "4,99", "-2,00" and then "2,99" for one thing."""
    lines = ["1,99 item", "3,29 item", "4,99 item", "-2,00 discount", "2,99 item",
             "8,27 subtotal", "0,39 tax", "0,39 service", "8,27 total"]
    paper = papers.Paper(tmp_path / "b.jpg")
    papers.judge(paper, ["total"], {"Lines": lines})
    assert paper.check == "checked: total adds up (3 items - discount)"
    paper = papers.Paper(tmp_path / "b.jpg")  # one cent off: a thing of its own
    papers.judge(paper, ["total"], {"Lines": [*lines[:4], "2,98 item", *lines[5:]]})
    assert paper.check.startswith("look at this")


def test_a_count_does_not_show_which_sign_is_before_the_cents():
    assert judged(["total"], item="8.000", other="1.00", total="8.000")[0] == [D(8000)]


def test_a_digit_that_got_lost_does_not_pass_as_cents():
    """23.000 read as 23.00 makes the point a decimal point, and then 23.000 is 23 too."""
    cells, said = judged(["total"], item="23.000", total="23.00")
    assert said.startswith("look at this: amounts written in two ways: 23.000, 23.00")
    cells, said = judged(["total"], item=["1.250.000", "23.000"], total="1.273.000")
    assert cells == [D(1273000)] and said.startswith("checked")


def test_a_column_has_the_name_people_use_and_says_if_it_was_not_checked():
    assert judged(["amount", "vat", "deposit"], item=["4.00", "6.00"], tax="1.20", total="10.00",
                  deposit="3.00") == (
        [D("10.00"), D("1.20"), D("3.00")],
        "checked: total adds up (2 items); vat not checked; deposit not checked")
    assert judged(["tax", "discount"], subtotal="10.00", tax=["0.50", "0.70"], discount="-1.00",
                  total="10.20") == (
        [D("1.20"), D("1.00")], "checked: total adds up (subtotal + tax - discount)")


def test_only_what_the_columns_need_is_asked():
    words, schema = question(["shop", "date"])
    assert schema["required"] == ["shop", "date"] and "subtotal" not in words
    words, schema = question(["shop", "total", "vat", "deposit"])
    assert schema["required"] == ["shop", "deposit", papers.LINES], "the long list comes last"
    assert words.startswith('Copy these from the paper: "shop" (only the name), "deposit".\n')
    assert '"seller address", "seller" (only the name)' in question(["seller address", "seller"])[0]
    assert question(["price"])[1]["required"] == [papers.LINES]


def test_only_a_proper_amount_can_be_written_into_a_line():
    for good in ("73.00", "1.250,50", "25 000", "1,23,456.00", "1.234.567", "0.750", "-5.00",
                 "1'234.50", "12"):
        assert re.fullmatch(papers.AMOUNT, good), good
    for bad in ("25.", "73.00,73.00,73", "1.25.00", "RM 4", ">- 105.66", "", "1234567890"):
        assert not re.fullmatch(papers.AMOUNT, bad), bad


def test_an_answer_that_goes_in_circles_is_noticed():
    def said(*rows):
        return papers._in_circles('{"shop": "[A]", "Lines": ["' + '", "'.join(rows))

    for circle in (["9.00 other"], ["9.00 cash", "1.00 change"], ["2 item", "3 tax", "4 other"]):
        assert said("9.00 item", "9.00 total", *circle * 8)
    assert not said(*["9.00 item"] * 20), "twenty times the same thing was bought"
    assert not said("9.00 item", "9.00 total", *["9.00 other"] * 5)


# ---------------------------------------------------------------------- #
# A whole batch
# ---------------------------------------------------------------------- #
def tokens(*pieces):
    """What Ollama sends: "a" is certain, ("3", .5, "8", .4) had a rival."""
    made = []
    for piece in pieces:
        text, *odds = (piece, 1.0) if isinstance(piece, str) else piece
        rivals = zip(odds[1::2], odds[2::2], strict=True)
        made.append({"token": text, "logprob": math.log(odds[0]), "top_logprobs": [
            {"token": t, "logprob": math.log(p)} for t, p in [(text, odds[0]), *rivals]]})
    return made


def test_how_sure_a_value_is_depends_on_its_most_doubtful_digit():
    sure = papers._sure(tokens(
        '{"', "date", '": "', "1", ("2", .6, "7", .2), '", "', "Lines", '": ["',
        # the first digit: the model also thinks of other lines of the paper there
        ("3", .3, "2", .6), "5", ".", ("1", .5, '"', .5), "7", " total", '", "',
        "3", "5", ".", ("1", .4, "7", .5), "7", " cash", '", "', "9", " tax", '"]}'))
    assert sure == pytest.approx({"date": 1, "12": .75, "Lines": 1, "35.17 total": 1,
                                  "35.17 cash": 4 / 9, "9 tax": 1})


def test_a_total_from_digits_the_model_guessed_is_not_called_checked():
    """A tiny receipt in a large photo: 35.17 was the total, and the rest was made up to fit."""
    def paper(columns=("date", "total"), **sure):
        made = Paper(Path("a.jpg"), sure={k.replace("_", " "): v for k, v in sure.items()})
        judge(made, list(columns), got(date="12/02/96", subtotal="35.17", tax="1.39",
                                       total="36.56", cash="36.56", other="4.00"))
        return made.check

    fine = "checked: total adds up (subtotal + tax)"
    assert paper() == fine
    assert paper(**{"1.39_tax": .55}) == "look at this: hard to read: 1.39"
    assert paper(**{"36.56_total": .5, "36.56_cash": .9}) == fine, "printed twice, read once"
    assert paper(**{"4.00_other": .1}) == fine, "not needed for the sum"
    assert paper(**{"12/02/96": .4}) == "look at this: hard to read: 12/02/96"
    assert paper(["total"], **{"12/02/96": .4}) == fine


def test_a_doubtful_photo_gets_a_closer_look_at_the_paper_alone(photo):
    Image = pytest.importorskip("PIL.Image")
    files = [photo("large.png", size=(3000, 4000)), photo("small.png", size=(600, 800))]
    im = Image.new("RGB", (3000, 4000), "gray")  # a receipt on a large table
    for y in range(100, 4000, 200):
        im.paste("black", (100, y, 2900, y + 20))
    im.save(files[0])
    seen, second, box = [], {}, {"bbox_2d": [0, 0, 500, 500]}

    def read(paper, words, schema):
        with Image.open(io.BytesIO(paper.pictures[0])) as im:
            seen.append((paper.file.stem, words == papers.WHERE, im.width * im.height))
        if words == papers.WHERE:
            return box
        return second if len(seen) == 3 else got(total="19.38", item=["9.99", "9.99"])

    def check(columns=("total",)):
        seen.clear()
        return [p.check for p in read_papers(files, list(columns), read, workers=1)]

    wrong = "look at this: 2 items makes 19.98, the total is 19.38"
    second |= got(total="19.98", item=["9.99", "9.99"])
    assert check() == ["checked: total adds up (2 items)", wrong]
    assert [(name, where) for name, where, _ in seen] == [
        ("large", False), ("large", True), ("large", False), ("small", False)]
    assert seen[1][2] <= papers.SMALL * 1.01, "a small copy is enough to find the paper"
    second |= got()
    assert check()[0] == "look at this: no total found", "no better, so the closer look counts"
    box.clear()
    assert check()[0] == wrong, "the paper was not found: the first look has to do"


def test_a_zero_alone_does_not_decide_between_thousands_and_cents():
    paper = Paper(Path("a.jpg"))
    judge(paper, ["total"], got(item=["1.250", "25.000"], tax="0.000", total="26.250"))
    assert "26.250: thousands or cents?" in paper.problems
    paper = Paper(Path("a.jpg"))  # a price below one shows it
    judge(paper, ["total"], got(item=["1.250", "0.750"], tax="0.000", total="2.000"))
    assert paper.cells["total"] == 2 and not paper.problems


def test_an_amount_with_digits_that_are_not_on_the_paper_is_not_called_checked():
    """ "5.90 SR" became 5.900.000, and with every other amount a million times larger the sum
    still fitted."""
    sure = papers._sure(tokens(
        '["', "5", ".", "9", "0", ("0", .01, " SR", .9), ".", "0", "0", "0", " total", '", "',
        "1", "6", ",", "5", "0", ("0", .94, " item", .05), " item", '"]'))
    assert sure == {"5.900.000 total": 0, "16,500 item": 1}

    def check(sure=None, **values):
        paper = Paper(Path("a.jpg"), sure=sure or {})
        judge(paper, ["total"], got(**values))
        return paper.check

    grown = dict(item=["5.900.000"], total="5.900.000")
    assert check(**grown) == "checked: total adds up (1 item)", "this can be real money"
    for line in ("total", "item"):
        assert "5.900.000: too many digits" in check({f"5.900.000 {line}": 0}, **grown)
    assert "0.450.000: too many digits" in check(subtotal="7.500.000", tax="0.450.000",
                                                 total="7.950.000")
    assert "65.100.000.000.000: too many digits" in check(total="65.100.000.000.000")
    assert "digits" not in check(total="157 929,37", other="0.123.456")


def test_two_looks_that_read_different_things_say_so(photo):
    """On a real bill the first look read the right date and the closer look another one."""
    looks = []

    def read(paper, words, schema):
        return {"bbox_2d": [0, 0, 500, 500]} if words == papers.WHERE else looks.pop(0)

    def check(first, closer):
        looks[:] = [first, closer]
        file = photo("large.png", size=(3000, 4000))
        return read_papers([file], ["date", "total"], read, workers=1)[0].check

    off = {"item": ["9.99", "9.99"]}
    assert "date read as 31/03/2017, then as 22/12/2016" in check(
        got(date="31/03/2017"), got(date="22/12/2016"))
    assert "read as" not in check(got(date="2020-01-09 13:18"), got(date="2020-01-09"))
    assert "total read as 19.38, then as 19.36" in check(
        got(date="2020-01-09", total="19.38", **off), got(date="2020-01-09", total="19.36", **off))
    assert check(got(date="2020-01-09", total="19.38", **off),
                 got(date="2020-01-09", total="19.98", **off)) == "checked: total adds up (2 items)"


def small_pdf(*lines: str, trailer: str = "") -> bytes:
    page = "BT /F 12 Tf 20 160 Td 14 TL " + " ".join(f"({x}) Tj T*" for x in lines) + " ET"
    parts = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
             "<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Contents 4 0 R"
             "/Resources<</Font<</F 5 0 R>>>>>>",
             f"<</Length {len(page)}>>stream\n{page}\nendstream",
             "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    return ("%PDF-1.4\n" + "".join(f"{i} 0 obj{p}endobj\n" for i, p in enumerate(parts, 1))
            + f"trailer<</Root 1 0 R{trailer}>>").encode()


@pytest.fixture
def photo(tmp_path):
    """photo("a.png", 1) writes a picture; another number, another picture."""
    Image = pytest.importorskip("PIL.Image")

    def make(name, shade=0, size=(60, 90)):
        Image.new("RGB", size, (shade, 200, 90)).save(tmp_path / name)
        return tmp_path / name
    return make


def answers(**by_stem):
    """A reader that knows the papers by their file name."""
    def read(paper, words, schema):
        return got(**by_stem[paper.file.stem])
    return read


def test_rows_keep_their_order_and_one_bad_paper_costs_only_itself(photo, tmp_path):
    files = [photo("slow.png", 1), photo("bad.png", 2), photo("quick.png", 3), tmp_path / "x.heic",
             tmp_path / "broken.jpg"]
    files[3].write_bytes(b"x")
    files[4].write_bytes(b"not a picture")

    def read(paper, words, schema):
        if paper.file.stem == "bad":
            raise RuntimeError("the model stopped")
        time.sleep(0.1 if paper.file.stem == "slow" else 0)
        return {"shop": paper.file.stem}

    said = []
    rows = read_papers(files, ["shop"], read, progress=said.append)
    assert [p.file for p in rows] == files
    assert [p.failed for p in rows] == [False, True, False, True, True]
    assert [p.check for p in rows if p.failed] == [
        "look at this: could not be read: the model stopped",
        "look at this: could not be read: HEIC photos cannot be read yet, save it as JPG",
        "look at this: could not be read: the file cannot be opened (UnidentifiedImageError)"]
    assert [x[:6] for x in said] == [f"{n} of 5" for n in range(6)]


def test_stop_works_in_the_middle_of_a_paper(photo):
    forever, started = threading.Event(), time.perf_counter()
    try:
        with pytest.raises(Cancelled):
            read_papers([photo("a.png")], ["shop"], lambda *a: forever.wait(20) and {},
                        cancelled=lambda: time.perf_counter() - started > 0.2)
        assert time.perf_counter() - started < 2
    finally:
        forever.set()


def test_the_batch_shows_if_the_day_or_the_month_comes_first(photo):
    files = [photo("a.png", 1), photo("b.png", 2)]
    for clear, day in [("25/12/2024", dt.date(2024, 4, 3)), ("12/25/2024", dt.date(2024, 3, 4))]:
        rows = read_papers(files, ["date"], answers(a={"date": "03/04/2024 21:13 T4"},
                                                    b={"date": clear}))
        assert rows[0].cells["date"] == day
        assert f"03/04/2024 read as {day:%d %b %Y}" in rows[0].check, "said, because it is a guess"
        assert rows[1].cells["date"] == dt.date(2024, 12, 25) and "read as" not in rows[1].check


def test_the_same_paper_twice_is_said(photo):
    files = [photo("a.png", 1), photo("copy.png", 1), photo("again.png", 2), photo("other.png", 3)]
    bill = {"shop": "Aarong", "total": "450"}
    rows = read_papers(files, ["shop", "total"], answers(
        a=bill, copy={"shop": "Arong", "total": "450"}, again=bill,
        other={"shop": "Aarong", "total": "9"}))
    assert ["the same as a.png" in p.check for p in rows] == [False, True, True, False]


def test_a_pdf_with_text_needs_no_picture_and_its_values_must_be_in_the_text(tmp_path):
    pytest.importorskip("pypdfium2")
    files = [tmp_path / n for n in ("good.pdf", "made_up.pdf", "locked.pdf", "damaged.pdf")]
    bill = small_pdf("Invoice 2044 of Star Tech Ltd", "Amount due 1,250.00", "thank you")
    files[0].write_bytes(bill)
    files[1].write_bytes(bill + b" ")
    files[2].write_bytes(small_pdf("x", trailer=f"/ID[<00><00>]/Encrypt<</Filter/Standard/V 1/R 2"
                                                f"/P -44/O<{'11' * 32}>/U<{'22' * 32}>>>"))
    files[3].write_bytes(b"%PDF-1.4 cut off")

    def read(paper, words, schema):
        assert "Star Tech Ltd" in paper.text and not paper.pictures
        return got(shop="Star Tech  LTD",
                   total="1,250.00" if paper.file.stem == "good" else "1,520.00")

    rows = read_papers(files, ["shop", "total"], read)
    assert [p.check for p in rows] == [
        "checked: every value is in the text of the PDF",
        "look at this: total is not in the text of the PDF: 1,520.00",
        "look at this: could not be read: it is locked with a password",
        "look at this: could not be read: the PDF is damaged"]


def test_pages_that_were_not_read_are_said(tmp_path):
    pdfium = pytest.importorskip("pypdfium2")
    page, long = pdfium.PdfDocument(small_pdf("Amount due 1,250.00 thank you")), tmp_path / "a.pdf"
    five = pdfium.PdfDocument.new()
    for _ in range(5):
        five.import_pages(page)
    five.save(long)
    assert read_papers([long], ["total"], lambda *_: got(total="1,250.00"))[0].check == (
        "checked: every value is in the text of the PDF; only the first 3 of 5 pages were read")


def test_a_scanned_pdf_and_a_large_photo_become_small_pictures(photo, tmp_path):
    pytest.importorskip("pypdfium2")
    from PIL import Image

    (tmp_path / "scan.pdf").write_bytes(small_pdf())
    for file in (tmp_path / "scan.pdf", photo("large.jpg", size=(3000, 4000))):
        paper = papers.open_paper(file)
        with Image.open(io.BytesIO(paper.pictures[0])) as im:
            assert 0.9 < im.width * im.height / papers.PIXELS < 1.02 and not paper.text


def test_the_empty_border_is_cut_off_so_the_letters_stay_large():
    """A small receipt on a large white scan was made smaller until nobody could read it."""
    Image = pytest.importorskip("PIL.Image")
    for ground, ink in (("white", "black"), ("black", "white")):
        scan = Image.new("RGB", (2400, 3200), ground)
        assert papers._trim(scan).size == scan.size, "nothing on it: as it is"
        scan.paste(ink, (2300, 3100, 2303, 3103))  # dust
        for y in range(400, 1200, 40):
            scan.paste(ink, (300, y, 900, y + 20))
        small = papers._trim(scan)
        assert 600 <= small.width < 680 and 780 <= small.height < 860
        assert small.getpixel((small.width // 2, 30)) != small.getpixel((2, 2))


@pytest.mark.parametrize("name", ["table.xlsx", "table.csv"])
def test_the_table_has_real_numbers_and_never_runs_what_a_paper_says(name, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    trap = '=HYPERLINK("http://x.example","click")'
    rows = [Paper(tmp_path / "a #1.jpg", checked=["total adds up (2 items)"], cells={
                "shop": "Aarong \x07", "date": dt.date(2024, 4, 3), "total": D("-1250.50")}),
            Paper(tmp_path / "=b.jpg", problems=["no date found"], cells={
                "shop": trap, "date": None, "total": D(45000)})]
    dest = tmp_path / name
    write_table(dest, ["shop", "date", "total"], rows)
    if dest.suffix == ".csv":
        assert files_in_table(dest) == ["a #1.jpg", "'=b.jpg"]
        table = list(csv.reader(dest.open(encoding="utf-8-sig", newline="")))
        assert table[0] == ["file", "shop", "date", "total", "check"]
        assert table[1][2:] == ["2024-04-03", "-1250.50", "checked: total adds up (2 items)"]
        assert table[2][1] == "'" + trap and table[2][3] == "45000"
        return
    assert files_in_table(dest) == ["a #1.jpg", "=b.jpg"]
    sheet = openpyxl.load_workbook(dest).active
    assert [c.value for c in sheet[2]] == ["a #1.jpg", "Aarong ", dt.datetime(2024, 4, 3), -1250.5,
                                           "checked: total adds up (2 items)"]
    assert sheet["A2"].hyperlink.target == "a%20%231.jpg", "one click opens the paper"
    assert (sheet["B3"].value, sheet["B3"].data_type) == (trap, "s"), "text, not a formula"
    assert sheet["D3"].value == 45000 and sheet["E3"].value == "look at this: no date found"


# ---------------------------------------------------------------------- #
# The tool, in a sandbox
# ---------------------------------------------------------------------- #
@pytest.fixture
def receipts(agent, photo):
    """Three photos in ~/Downloads/receipts, and a reader that knows them."""
    pytest.importorskip("openpyxl")
    pytest.importorskip("pypdfium2")
    folder = agent.ctx.home / "Downloads" / "receipts"
    folder.mkdir(parents=True)
    for i, name in enumerate(("r10.png", "r2.png", "r1.png")):
        photo(name, i).rename(folder / name)
    (folder / "notes.txt").write_text("not a paper", encoding="utf-8")
    agent.ctx.reader = lambda: answers(
        r1={"shop": "Aarong", "total": "11.00", "subtotal": "10.00", "tax": "1.00"},
        r2={"shop": "Agora", "total": "5.00"}, r10={"shop": "Meena", "total": None})
    return folder


def to_table(agent, **args):
    step = Step(id="s1", tool="files.to_table", args={"columns": ["Shop", "total"], **args})
    return agent.executor.run(Plan(plan_id="p", steps=[step]), "table",
                              agent.episodes.start("table", "test"))


def test_a_folder_becomes_a_table_that_undo_takes_away(agent, receipts):
    out = to_table(agent, papers="~/Downloads/receipts", dest="~/Desktop/spending.xlsx")
    assert out.ok and out.records[0].message == (
        "created ~/Desktop/spending.xlsx: 3 paper(s), 1 checked, 1 with nothing to compare, "
        "1 to look at (r10.png)")
    table = agent.ctx.home / "Desktop" / "spending.xlsx"
    assert files_in_table(table) == ["r1.png", "r2.png", "r10.png"], "counted like a person"
    again = to_table(agent, papers=["~/Downloads/receipts/r1.png"], dest="~/Desktop/spending.xlsx")
    assert again.outputs["s1"]["path"].endswith("spending (1).xlsx"), "nothing is overwritten"
    assert agent.handle("undo").success
    assert table.exists() and not table.with_name("spending (1).xlsx").exists()


def test_the_folder_a_request_names_is_found(agent, receipts):
    """Seen with real receipts: the model searched only in Downloads, they were one folder down."""
    from reflex.perception.state import collect_state

    (agent.ctx.home / "Desktop" / "New folder").mkdir(parents=True)
    key = "folders_the_request_may_mean"
    assert collect_state(agent.ctx, "put the receipts in my downloads into a table")[key] == [
        "~/Downloads/receipts"]
    assert collect_state(agent.ctx, "read every receipt in Downloads")[key]
    for other in ("create a new folder on the desktop", "turn on dark mode", "open downloads"):
        assert key not in collect_state(agent.ctx, other), "the prompt stays as it was"
    assert to_table(agent, papers="~/Downloads", dest="~/Desktop/t.xlsx").ok
    photo = agent.ctx.home / "Downloads" / "holiday"
    photo.mkdir()
    (photo / "beach.png").write_bytes((receipts / "r1.png").read_bytes())
    assert not to_table(agent, papers="~/Downloads", dest="~/Desktop/u.xlsx").ok, "which one?"


def add(agent, dest, *names):
    return to_table(agent, papers=[f"~/Downloads/receipts/{n}" for n in names], dest=dest, add=True)


def test_rows_are_added_below_and_what_a_person_changed_stays(agent, receipts):
    from openpyxl import load_workbook

    table = agent.ctx.home / "Desktop" / "spending.xlsx"
    assert add(agent, "~/Desktop/spending.xlsx", "r1.png").ok, "it makes the table the first time"
    book = load_workbook(table)
    sheet = book["Papers"]
    sheet["B2"], sheet["E1"], sheet["E2"] = "Aarong, Gulshan", "project", "office"
    book.save(table)

    out = add(agent, "~/Desktop/spending.xlsx", "r2.png", "r10.png")
    assert out.ok and out.records[0].message == (
        "added to ~/Desktop/spending.xlsx: 2 paper(s), 1 with nothing to compare, "
        "1 to look at (r10.png)")
    sheet = load_workbook(table)["Papers"]
    assert [c.value for c in sheet["A"]] == ["file", "r1.png", "r2.png", "r10.png"]
    assert (sheet["B2"].value, sheet["E2"].value, sheet["C3"].value) == (
        "Aarong, Gulshan", "office", 5)
    assert sheet["A3"].hyperlink.target == "../Downloads/receipts/r2.png"
    assert sheet.auto_filter.ref == "A1:D4" and sheet["C3"].number_format == "#,##0.00"
    assert not list(table.parent.glob(".*")), "nothing is left beside the table"

    sheet.parent["Papers"]["E3"] = "home"  # changed after the two rows came
    sheet.parent.save(table)
    assert agent.handle("undo").success
    sheet = load_workbook(table)["Papers"]
    assert [c.value for c in sheet["A"]] == ["file", "r1.png"]
    assert sheet["B2"].value == "Aarong, Gulshan"


def test_undo_takes_only_its_own_rows(agent, receipts):
    from openpyxl import load_workbook

    table = agent.ctx.home / "Desktop" / "t.xlsx"
    for name in ("r1.png", "r2.png", "r10.png"):
        assert add(agent, "~/Desktop/t.xlsx", name).ok
    papers.take_from_table(table, [[3, "r2.png"]])
    sheet = load_workbook(table)["Papers"]
    assert [c.value for c in sheet["A"]] == ["file", "r1.png", None, "r10.png"]
    assert sheet["A4"].hyperlink.target.endswith("r10.png") and not sheet["A3"].hyperlink
    papers.take_from_table(table, [[9, "r10.png"], [3, "gone.png"]])
    assert [c.value for c in load_workbook(table)["Papers"]["A"]][:2] == ["file", "r1.png"]


def test_a_paper_that_is_in_the_table_already_gets_a_warning(agent, receipts):
    for dest in ("~/Desktop/t.xlsx", "~/Desktop/t.csv"):
        assert add(agent, dest, "r1.png", "r2.png").ok
        out = add(agent, dest, "r1.png")
        assert out.outputs["s1"]["to_look_at"] == ["r1.png"], dest
        assert out.outputs["s1"]["added"] == [[4, "r1.png"]]
    text = (agent.ctx.home / "Desktop" / "t.csv").read_bytes().decode("utf-8")
    assert "the same as r1.png (row 2)" in text
    assert text.startswith("\ufefffile,shop,total,check\r\n")
    assert agent.handle("undo").success
    assert files_in_table(agent.ctx.home / "Desktop" / "t.csv") == ["r1.png", "r2.png"]


def test_rows_go_only_into_a_table_that_reflex_made_and_nobody_has_open(agent, receipts):
    from openpyxl import Workbook

    desk = agent.ctx.home / "Desktop"
    desk.mkdir(exist_ok=True)
    (desk / "own.csv").write_text("date,amount\n1 May,5\n", encoding="utf-8")
    (desk / "broken.xlsx").write_text("no table", encoding="utf-8")
    Workbook().save(desk / "other.xlsx")
    for name in ("open", "pic"):
        assert add(agent, f"~/Desktop/{name}.xlsx", "r1.png").ok
    with zipfile.ZipFile(desk / "pic.xlsx", "a") as parts:
        parts.writestr("xl/charts/chart1.xml", "<c/>")
    (desk / ".~lock.open.xlsx#").write_text("LibreOffice")
    for name, why in [("own.csv", "only to a table that I made"), ("broken.xlsx", "cannot read"),
                      ("other.xlsx", "only to a table that I made"), ("pic.xlsx", "chart"),
                      ("open.xlsx", "open in another program")]:
        before = (desk / name).read_bytes()
        out = add(agent, f"~/Desktop/{name}", "r2.png")
        assert not out.ok and why in out.records[0].message, name
        assert (desk / name).read_bytes() == before


def test_a_table_saved_by_somebody_else_meanwhile_is_read_again(agent, receipts, monkeypatch):
    from openpyxl import load_workbook

    table = agent.ctx.home / "Desktop" / "t.xlsx"
    assert add(agent, "~/Desktop/t.xlsx", "r1.png").ok
    real, times = papers.shutil.copymode, []

    def meanwhile(*args):
        real(*args)
        if not times:
            book = load_workbook(table)
            book["Papers"]["B2"] = "changed by hand"
            book.save(table)
        times.append(1)

    monkeypatch.setattr(papers.shutil, "copymode", meanwhile)
    assert add(agent, "~/Desktop/t.xlsx", "r2.png").ok
    sheet = load_workbook(table)["Papers"]
    assert sheet["B2"].value == "changed by hand" and sheet["A3"].value == "r2.png"
    assert len(times) == 2


def test_receipts_are_told_from_other_pictures(agent, receipts, photo):
    def read(paper, words, schema):
        assert words == papers.WHAT
        known = {"r1": "receipt", "r2": "invoice"}
        return {"this_is": known.get(paper.file.stem, "something else")}

    agent.ctx.reader = lambda: read
    (receipts / "bad.png").write_bytes(b"no picture")
    step = Step(id="s1", tool="papers.find", args={"files": [
        str(receipts / n) for n in ("r1.png", "r2.png", "r10.png", "bad.png")]})
    out = agent.executor.run(Plan(plan_id="p", steps=[step]), "x",
                             agent.episodes.start("x", "test"))
    assert [Path(p).name for p in out.outputs["s1"]["paths"]] == ["r1.png", "r2.png"]
    assert [u.split(":")[0] for u in out.outputs["s1"]["unread"]] == ["bad.png could not be read"]


def test_nothing_is_written_if_no_paper_could_be_read(agent, receipts):
    def down(paper, words, schema):
        raise OSError("Ollama is not running")

    agent.ctx.reader = lambda: down
    out = to_table(agent, papers="~/Downloads/receipts", dest="~/Desktop/t.xlsx")
    assert not out.ok and "Ollama is not running" in out.message
    assert not (agent.ctx.home / "Desktop" / "t.xlsx").exists()
    for papers_, why in [("~/Downloads/receipts/gone.png", "Not found"),
                         ("~", "no pictures")]:
        out = to_table(agent, papers=papers_, dest="~/t.xlsx")
        assert not out.ok and why in out.message


def test_papers_never_go_to_another_computer(agent, receipts):
    from reflex.adapters.base import NotSupported

    for changes in ({"provider": "anthropic"}, {"provider": "offline"},
                    {"provider": "ollama", "ollama_host": "http://192.168.0.9:11434"},
                    {"provider": "ollama", "base_url": "https://example.com"}):
        agent.llm = LLMClient(replace(agent.ctx.config.llm, **changes))
        with pytest.raises(NotSupported, match="only by a model on this computer"):
            agent._reader()
    agent.ctx.reader = agent._reader
    out = to_table(agent, papers="~/Downloads/receipts", dest="~/Desktop/t.xlsx")
    assert not out.ok and "only by a model on this computer" in out.message


def test_text_goes_to_the_planner_until_a_picture_needs_a_model_that_can_see(monkeypatch):
    used, counted, sees = [], [], set()
    monkeypatch.setattr(LLMClient, "can_see", lambda self: self.config.ollama_model in sees)

    def complete(self, system, user, schema=None, image=None):
        used.append((self.config.ollama_model, self.config.ollama_num_ctx, bool(image)))
        return LLMResponse('{"shop": "Aarong"}', "ollama", self.config.ollama_model)

    monkeypatch.setattr(LLMClient, "complete", complete)
    cfg = LLMConfig(provider="ollama", ollama_model="planner", paper_model="eyes",
                    vision_model="small-eyes")
    photo_, text = Paper(papers.Path("a.jpg"), [b"x"]), Paper(papers.Path("a.pdf"), text="Aarong")
    for installed, model in [({"planner", "eyes"}, "planner"), ({"eyes", "small-eyes"}, "eyes"),
                        ({"small-eyes"}, "small-eyes")]:
        sees.clear()
        sees.update(installed)
        read = papers.LocalReader(LLMClient(cfg), counted.append)
        for paper in (text, photo_, text):
            assert read(paper, "?", {}) == {"shop": "Aarong"}
        assert used[-3:] == [("planner", 8192, False), (model, 8192, True), (model, 8192, False)], \
            "same context window, and the models do not take turns"
    assert len(counted) == 9, "every reading is counted as a model call"

    for text, rows in [('{"Lines": ["9.00 item", "9.00 total"]}\n', ["9.00 item", "9.00 total"]),
                       ('{"Lines": ["9.00 item", "9.00 total", "9.0', ["9.00 item", "9.00 total"])]:
        monkeypatch.setattr(LLMClient, "complete", lambda self, *a, text=text, **k: LLMResponse(
            text, "ollama", self.config.ollama_model))
        assert read(photo_, "?", {}) == {"Lines": rows}, "a stopped answer keeps its full lines"
    sees.clear()
    with pytest.raises(papers.Unreadable, match="ollama pull"):
        papers.LocalReader(LLMClient(cfg), counted.append)(photo_, "?", {})


def test_rows_that_a_rule_adds_are_never_formulas(tmp_path):
    """Nobody looks when a rule adds a downloaded file to a table."""
    from openpyxl import load_workbook

    trap = '=HYPERLINK("http://x.example","click")'

    def paper(name, shop, total):
        made = papers.Paper(tmp_path / name)
        made.cells = {"shop": shop, "total": D(total)}
        return made

    for ending in ("xlsx", "csv"):
        table = tmp_path / f"t.{ending}"
        papers.write_table(table, ["shop", "total"], [paper("a.jpg", "Shop", "-3.50")])
        papers.add_to_table(table, ["shop", "total"], [paper("=1+1.jpg", trap, "-4.20"),
                                                       paper("b.jpg", "\n@x", "5")])
    sheet = load_workbook(tmp_path / "t.xlsx").active
    assert [(sheet.cell(3, c).data_type) for c in (1, 2, 3)] == ["s", "s", "n"]
    assert (sheet["B3"].value, sheet["C3"].value) == (trap, -4.2)
    lines = (tmp_path / "t.csv").read_text(encoding="utf-8-sig")
    assert "\n'=1+1.jpg,\"'=HYPERLINK(" in lines and ",-4.20," in lines and "\"'\n@x\",5" in lines
