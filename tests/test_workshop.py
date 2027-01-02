"""PDFs and photos without a model: reflex/workshop.py and reflex/tools/workshop.py."""

import io
import random
import re
from types import SimpleNamespace

import pytest

from reflex.core.left_out import left_out
from reflex.core.schemas import Plan, Step
from reflex.everyday import parts
from reflex.llm.client import LLMResponse
from reflex.tools import get_tool
from reflex.tools.registry import special_tools

pytest.importorskip("PIL.Image")
pytest.importorskip("pypdfium2")
from PIL import Image, ImageDraw  # noqa: E402
from test_papers import small_pdf  # noqa: E402

from reflex import workshop as shop  # noqa: E402

PLACE = 0x8825  # the GPS block of a photo


def pdf(*pages: str, form: str = "") -> bytes:
    """A PDF with one line of text on each page, and if asked a filled-in field on the first."""
    field = 4 + 2 * len(pages)
    kids = " ".join(f"{4 + 2 * n} 0 R" for n in range(len(pages)))
    fields = f"/AcroForm<</Fields[{field} 0 R]/DR<</Font<</F 3 0 R>>>>/DA(/F 12 Tf 0 g)>>"
    objects = ["<</Type/Catalog/Pages 2 0 R" + (fields if form else "") + ">>",
               f"<</Type/Pages/Kids[{kids}]/Count {len(pages)}>>",
               "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    for n, text in enumerate(pages):
        draw = f"BT /F 12 Tf 20 160 Td ({text}) Tj ET"
        objects += ["<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Resources<</Font<</F 3 0 R>>>>"
                    f"/Contents {5 + 2 * n} 0 R"
                    + (f"/Annots[{field} 0 R]" if form and n == 0 else "") + ">>",
                    f"<</Length {len(draw)}>>stream\n{draw}\nendstream"]
    if form:
        look = f"/Tx BMC BT /F 12 Tf 2 5 Td ({form}) Tj ET EMC"
        objects += [f"<</Type/Annot/Subtype/Widget/FT/Tx/T(name)/V({form})/Rect[20 60 200 80]/F 4"
                    f"/DA(/F 12 Tf 0 g)/AP<</N {field + 1} 0 R>>/P 4 0 R>>",
                    "<</Type/XObject/Subtype/Form/BBox[0 0 180 20]/Resources<</Font<</F 3 0 R>>>>"
                    f"/Length {len(look)}>>stream\n{look}\nendstream"]
    return ("%PDF-1.4\n" + "".join(f"{n} 0 obj{o}\nendobj\n" for n, o in enumerate(objects, 1))
            + "trailer<</Root 1 0 R>>").encode()


def texts(path) -> list[str]:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(path)
    found = [page.get_textpage().get_text_bounded().strip() for page in doc]
    doc.close()
    return found


def picture(path, size=(800, 600), place=True, turned=1, **how):
    """A photo with a place in its data, and enough detail to be hard to pack."""
    im = Image.effect_noise(size, 40).convert("RGB")
    ImageDraw.Draw(im).rectangle((0, 0, size[0] // 4, size[1] // 4), fill="red")
    exif = Image.Exif()
    exif[0x0112] = turned
    if place:
        exif[PLACE] = {1: "N", 2: (23.0, 48.0, 0.0), 3: "E", 4: (90.0, 25.0, 0.0)}
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, exif=exif, **how)
    return path


@pytest.fixture
def down(agent):
    folder = agent.ctx.home / "Downloads"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*"):
        old.unlink()
    return folder


def done(agent, request: str):
    """Runs a sentence that must need no model; returns its last step."""
    result = agent.handle(request)
    assert (result.status, result.rung, result.model_calls) == ("done", "R0", 0), result
    return result.steps[-1]


def refused(agent, request: str) -> str:
    result = agent.handle(request)
    assert (result.status, result.rung, result.model_calls) == ("failed", "R0", 0), result
    return result.message


# ---------------------------------------------------------------------- #
# Sentences
# ---------------------------------------------------------------------- #
@pytest.mark.parametrize(("said", "skill", "values"), [
    ("merge a.pdf and b.pdf", "join_pdf", {"files": "a.pdf and b.pdf", "dest": "", "under": ""}),
    ("combine cv.pdf, cover letter.pdf and me.jpg into one pdf called My Application",
     "join_pdf", {"files": "cv.pdf, cover letter.pdf and me.jpg", "dest": "My Application"}),
    ("merge terms and conditions.pdf and b.pdf into all of it.pdf", "join_pdf",
     {"files": "terms and conditions.pdf and b.pdf", "dest": "all of it.pdf"}),
    ("put the photos in my Assignment folder into one PDF under 5 MB", "join_pdf",
     {"files": "the photos in my Assignment folder", "under": "5 MB"}),
    ("turn my last 3 photos into a pdf", "join_pdf", {"files": "my last 3 photos"}),
    ("make a pdf from the scans in Downloads and keep it below 2mb", "join_pdf",
     {"files": "the scans in Downloads", "under": "2mb"}),
    ("merge every pdf in Downloads", "join_pdf", {"files": "every pdf in Downloads"}),
    ("take pages 2-5 and 8 out of book.pdf", "pdf_pages",
     {"do": "keep", "pages": "pages 2-5 and 8", "file": "book.pdf"}),
    ("extract the last 2 pages from the latest pdf i downloaded", "pdf_pages",
     {"do": "keep", "pages": "the last 2 pages", "file": "the latest pdf i downloaded"}),
    ("remove page three from my cv.pdf", "pdf_pages",
     {"do": "remove", "pages": "page three", "file": "my cv.pdf"}),
    ("how many pages does book.pdf have", "count_pages", {"file": "book.pdf"}),
    ("how many pages are in the latest pdf in Downloads", "count_pages",
     {"file": "the latest pdf in Downloads"}),
    ("split book.pdf into single pages", "pdf_pages", {"do": "split", "file": "book.pdf"}),
    ("convert slides.pdf to png", "pdf_pages", {"do": "pictures", "to": "png"}),
    ("save page 2 of slides.pdf as a picture", "pdf_pages", {"do": "pictures", "pages": "page 2"}),
    ("make me.jpg 300x300 under 100 KB", "change_photo",
     {"files": "me.jpg", "size": "300x300", "under": "100 KB", "to": ""}),
    ("Resize my signature.png to 300 by 80 pixels and under 60kb", "change_photo",
     {"files": "my signature.png", "size": "300 by 80", "under": "60kb"}),
    ("make a 300x300 copy of me.jpg", "change_photo", {"files": "me.jpg", "size": "300x300"}),
    ("make my latest photo 800 pixels wide", "change_photo", {"size": "800 pixels wide"}),
    ("convert logo.webp to jpg", "change_photo", {"files": "logo.webp", "to": "jpg"}),
    ("remove the location from the photos in Trip", "change_photo",
     {"files": "the photos in Trip", "size": "", "under": "", "to": ""}),
    ("compress report.pdf to 2 MB", "shrink_file", {"files": "report.pdf", "under": "2 MB"}),
    ("make the photos in my Trip folder smaller than 500 KB each", "shrink_file",
     {"files": "the photos in my Trip folder", "under": "500 KB"}),
])
def test_sentences_that_need_no_model(agent, said, skill, values):
    [(name, got)] = parts(said, agent.ctx)
    assert name == skill and values.items() <= got.items()


@pytest.mark.parametrize("said", [
    "compress the photos folder",  # a zip, as before
    "compress report.pdf", "merge the two branches", "make a folder called pdf",
    "split iris.csv into train and test", "remove page breaks from notes.txt",
    "merge my pdfs",  # which ones?
    "merge the pdfs in Downloads and email them to Naeem", "convert the video to mp4",
    "move the photos in Downloads to Pictures", "make a.pdf and b.pdf read-only",
    "put a.jpg in the pdf folder", "convert report.docx to pdf", "make the screen 300x300",
    "print pages 2-3 of book.pdf", "remove the location from my calendar event"])
def test_other_sentences_are_left_to_the_planner(agent, said):
    assert parts(said, agent.ctx) == []


@pytest.mark.parametrize(("said", "steps"), [
    ("merge a.pdf and b.pdf and open Downloads", ["join_pdf", "show_folder"]),
    ("mute the sound, merge a.pdf, c.pdf and b.pdf and open it", ["mute", "join_pdf", "open_made"]),
    ("make me.jpg 300x300 and convert logo.webp to jpg", ["change_photo", "change_photo"])])
def test_together_with_other_requests(agent, said, steps):
    assert [name for name, _ in parts(said, agent.ctx)] == steps


def test_open_it_needs_something_that_was_made(agent):
    assert parts("mute the sound and open it", agent.ctx) == []


@pytest.mark.parametrize(("request_", "hears"), [
    ("Merge the two PDFs I downloaded yesterday and tell me how long it is", True),
    ("My form wants a photo of at most 100 KB, can you fix me.jpg?", True),
    ("Move all images to Pictures", False), ("Turn on dark mode", False),
    ("Find the largest PDF in Documents", False)])
def test_the_planner_hears_of_the_tools_only_for_such_requests(request_, hears):
    tools = {"pdf.join", "pdf.pages", "pdf.count", "photos.change", "files.shrink"}
    assert set(special_tools(request_, "windows")) & tools == (tools if hears else set())


# ---------------------------------------------------------------------- #
# Photos
# ---------------------------------------------------------------------- #
def test_a_photo_for_a_form(agent, down):
    photo = picture(down / "me.jpg", (1200, 1600), turned=6)  # lies on its side: seen 1600 x 1200
    before = photo.read_bytes()
    step = done(agent, "make me.jpg 300x300 under 40 KB")
    made = down / "me 300x300.jpg"
    with Image.open(made) as im:
        assert im.size == (300, 300) and im.format == "JPEG" and not im.getexif()
        red, _, blue = im.getpixel((285, 15))  # the red corner is at the top right when upright
        assert red > 150 and blue < 90
    assert made.stat().st_size <= 40_000 and photo.read_bytes() == before
    assert "created ~/Downloads/me 300x300.jpg (cut at the sides to fit" in step.message
    agent.handle("undo")
    assert not made.exists() and photo.exists()


def test_a_signature_is_never_cut(agent, down):
    im = Image.new("RGB", (900, 600), "white")
    ImageDraw.Draw(im).line((10, 590, 890, 10), fill="black", width=12)
    im.save(down / "my signature.png")
    done(agent, "resize my signature.png to 300x80 under 60 KB")
    with Image.open(down / "my signature 300x80.jpg") as im:
        ink = im.convert("L").point(lambda v: 255 * (v < 128)).getbbox()
    assert im.size == (300, 80) and ink[1] < 4 and ink[3] > 76 and ink[0] > 80


def test_the_place_is_gone_and_the_picture_is_not(agent, down):
    photo = picture(down / "me.jpg", turned=6, quality=85,
                    xmp=b"<x:xmpmeta><exif:GPSLatitude>23,48N</exif:GPSLatitude></x:xmpmeta>")
    assert shop.place_data(photo)
    done(agent, "remove the location from me.jpg")
    made = down / "me without location.jpg"
    data = made.read_bytes()
    assert b"GPS" not in data and b"xmpmeta" not in data and not shop.place_data(made)
    with Image.open(photo) as old, Image.open(made) as new:
        assert dict(new.getexif()) == {0x0112: 6}  # it is still shown upright
        assert new.quantization == old.quantization and new.size == old.size


@pytest.mark.parametrize("ending", ["png", "webp", "jpg"])
def test_no_result_says_where_a_photo_was_taken(tmp_path, ending):
    photo = picture(tmp_path / f"me.{ending}")
    for how in ({}, {"to": "png"}, {"to": "webp"}, {"size": "100x100"}, {"limit": 30_000}):
        data, kind, _ = shop.change(photo, **how)
        made = tmp_path / f"new.{kind}"
        made.write_bytes(data)
        assert not shop.place_data(made) and b"eXIf" not in data, how


def test_many_photos_go_into_one_new_folder(agent, down):
    for n in range(3):
        picture(down / "Trip" / f"p{n}.jpg")
    small = picture(down / "Trip" / "tiny.jpg", (60, 60))
    step = done(agent, "make the photos in my Trip folder smaller than 50 KB each")
    made = down / "Trip" / "under 50 KB"
    assert sorted(f.name for f in made.iterdir()) == ["p0.jpg", "p1.jpg", "p2.jpg", "tiny.jpg"]
    assert all(f.stat().st_size <= 50_000 and not shop.place_data(f) for f in made.iterdir())
    with Image.open(made / "tiny.jpg") as im:
        assert im.size == (60, 60)
    assert small.exists() and "4 files" in step.message
    agent.handle("undo")
    assert not made.exists() and len(list((down / "Trip").iterdir())) == 4


def test_png_keeps_what_is_transparent_and_jpg_gets_white(tmp_path):
    Image.new("RGBA", (50, 50), (255, 0, 0, 0)).save(tmp_path / "logo.webp")
    for to, mode, corner in (("png", "RGBA", 0), ("jpg", "RGB", 254)):
        data, kind, _ = shop.change(tmp_path / "logo.webp", to=to)
        with Image.open(io.BytesIO(data)) as im:
            assert kind == to and im.mode == mode and min(im.getpixel((5, 5))) >= corner
            assert to == "jpg" or im.getpixel((5, 5))[3] == 0


def test_what_cannot_be_done_is_said_without_a_model(agent, down):
    picture(down / "me.jpg", (3000, 2000))
    (down / "phone.heic").write_bytes(b"x")
    (down / "broken.jpg").write_bytes(b"not a photo")
    (down / "locked.pdf").write_bytes(small_pdf("x", trailer=(
        "/ID[<00><00>]/Encrypt<</Filter/Standard/V 1/R 2/P -44"
        f"/O<{'11' * 32}>/U<{'22' * 32}>>>")))
    (down / "a.pdf").write_bytes(pdf("one", "two"))
    (agent.ctx.home / "Documents").mkdir(exist_ok=True)
    (agent.ctx.home / "Documents" / "a.pdf").write_bytes(pdf("other"))
    for said, why in (
            ("make me.jpg 3000x2000 under 20 KB", "cannot be smaller than about"),
            ("make phone.heic 300x300", "HEIC photos cannot be read yet"),
            ("convert broken.jpg to png", "broken.jpg cannot be opened"),
            ("make nothere.jpg 300x300", "I cannot find nothere.jpg"),
            ("split locked.pdf", "locked.pdf is locked with a password"),
            ("split a.pdf", "2 files are called a.pdf: "),
            ("remove page 3 from a.pdf in Downloads", "It has 2 pages"),
            ("remove pages 1-2 from a.pdf in Downloads", "No page would be left"),
            ("merge the pdfs in my Nowhere folder", 'I cannot find a folder called "Nowhere"'),
            ("make a.pdf in Downloads smaller than 1 KB", "has only")):
        if why == "has only":
            assert why in done(agent, said).message
        else:
            assert why in refused(agent, said), said
    assert {f.name for f in down.iterdir()} == {"me.jpg", "phone.heic", "broken.jpg", "locked.pdf",
                                                "a.pdf"}


# ---------------------------------------------------------------------- #
# PDFs
# ---------------------------------------------------------------------- #
def test_join_keeps_the_order_and_the_text(agent, down):
    for name in ("scan 10", "scan 2", "scan 1"):
        (down / "Homework" / f"{name}.pdf").parent.mkdir(exist_ok=True)
        (down / "Homework" / f"{name}.pdf").write_bytes(pdf(name))
    step = done(agent, "merge the pdfs in my Homework folder")
    assert texts(down / "Homework" / "Homework.pdf") == ["scan 1", "scan 2", "scan 10"]
    assert "scan 1.pdf, scan 2.pdf, scan 10.pdf; 3 pages" in step.message
    (down / "b.pdf").write_bytes(pdf("b one", "b two"))
    picture(down / "me.jpg", (900, 1200))
    done(agent, "merge b.pdf, scan 2.pdf and me.jpg into My papers.pdf")
    assert texts(down / "My papers.pdf") == ["b one", "b two", "scan 2", ""]
    assert b"GPS" not in (down / "My papers.pdf").read_bytes()
    done(agent, "merge b.pdf and scan 2.pdf into My papers.pdf")  # never over another file
    assert len(texts(down / "My papers (1).pdf")) == 3


def test_photos_into_a_pdf_under_a_limit(agent, down):
    for n in range(4):
        picture(down / "Pages" / f"{n}.jpg", (1600, 1200))
    done(agent, "put the photos in my Pages folder into one pdf under 400 KB")
    made = down / "Pages" / "Pages.pdf"
    assert 200_000 < made.stat().st_size <= 400_000 and len(texts(made)) == 4


def test_what_was_typed_into_a_form_stays_when_it_is_joined(agent, down):
    (down / "form.pdf").write_bytes(pdf("Name:", form="Rahim Uddin"))
    (down / "b.pdf").write_bytes(pdf("b"))
    done(agent, "merge form.pdf and b.pdf")
    first = texts(down / "Joined.pdf")[0]
    assert "Rahim Uddin" in first and "Name:" in first


def test_how_many_pages(agent, down):
    (down / "book.pdf").write_bytes(pdf("one", "two", "three"))
    assert done(agent, "How many pages does book.pdf have?").message == "book.pdf has 3 pages"
    assert "other.pdf" in refused(agent, "how many pages does other.pdf have")


def test_pages_out_of_a_pdf(agent, down):
    (down / "book.pdf").write_bytes(pdf("one", "two", "secret three", "four"))
    for said, name, left in (
            ("take pages 2-3 out of book.pdf", "book pages 2-3.pdf", ["two", "secret three"]),
            ("get the last page of book.pdf", "book last page.pdf", ["four"]),
            ("extract pages 4 and 1 from book.pdf", "book pages 4 and 1.pdf", ["four", "one"]),
            ("remove page three from book.pdf", "book without page three.pdf",
             ["one", "two", "four"])):
        done(agent, said)
        assert texts(down / name) == left, said
    import pypdfium2.raw as raw  # noqa: F401  (the removed text must not hide in the file)

    data = (down / "book without page three.pdf").read_bytes()
    assert b"secret" not in data
    done(agent, "split book.pdf")
    assert [texts(f)[0] for f in sorted((down / "book pages").iterdir())] == [
        "one", "two", "secret three", "four"]
    done(agent, "save page 2 of book.pdf as a picture")
    with Image.open(down / "book page 2.jpg") as im:
        assert im.size == (834, 556)


def test_a_pdf_gets_smaller_by_its_pictures_only(agent, down):
    import pypdfium2 as pdfium

    for n in range(3):
        picture(down / "S" / f"{n}.jpg", (1600, 1200))
    (down / "S" / "text.pdf").write_bytes(pdf("This stays text"))
    done(agent, "put the scans in my S folder into one pdf called Report")
    report = down / "S" / "Report.pdf"
    limit = report.stat().st_size // 3
    done(agent, f"make Report.pdf smaller than {limit // 1000} KB")
    made = next((down / "S").glob("Report under*.pdf"))
    assert made.stat().st_size <= limit and texts(made) == ["", "", "", "This stays text"]
    assert shop._same_look(report, made.read_bytes())
    assert not shop._same_look(report, pdf("a", "b", "c", "d"))

    some = random.Random(1)  # words that repeat would pack well
    (down / "words.pdf").write_bytes(pdf(*[f"{some.getrandbits(9000):x}" for _ in range(5)]))
    assert "it is mostly text" in refused(agent, "make words.pdf smaller than 2 KB")

    doc = pdfium.PdfDocument.new()  # a PNG with a hole: as a JPEG it would become black
    clear = Image.effect_noise((500, 500), 90).convert("RGBA")
    clear.putalpha(Image.linear_gradient("L").resize((500, 500)))
    page = doc.new_page(500, 500)
    image = pdfium.PdfImage.new(doc)
    image.set_bitmap(pdfium.PdfBitmap.from_pil(clear))
    image.set_matrix(pdfium.PdfMatrix().scale(500, 500))
    page.insert_obj(image)
    page.gen_content()
    assert shop._pictures([page]) == []


def test_page_numbers():
    for said, count, want in (("2-4, 8", 9, [1, 2, 3, 7]), ("the last 2 pages", 5, [3, 4]),
                              ("first page", 5, [0]), ("pages 3 to 1", 5, [2, 1, 0]),
                              ("all", 2, [0, 1]),
                              ("pages one and two", 4, [0, 1]),
                              ("all except the last page", 4, [0, 1, 2]),
                              ("without pages 2-3", 4, [0, 3])):
        assert shop.page_numbers(said, count) == want, said
    for said in ("0", "6", "the ones I like"):
        with pytest.raises(shop.Cannot):
            shop.page_numbers(said, 5)


def test_delete_the_original_never_means_the_new_file(agent, down, monkeypatch):
    asked = []
    monkeypatch.setattr(agent.executor, "confirm",
                        lambda step, decision: asked.append(decision.effect) or True)

    def run(file, under):
        picture(down / file, (900, 900))
        plan = Plan(plan_id="p", rung="R1", steps=[
            Step(id="s1", tool="photos.change", args={"files": file, "under": under}),
            Step(id="s2", tool="files.trash", args={"paths": "$s1.originals"}, after=["s1"])])
        return agent.executor.run(plan, f"make {file} smaller and delete the original", 1)

    assert run("me.jpg", "100 KB").ok and "me.jpg" in asked[-1]
    assert [f.name for f in down.iterdir()] == ["me under 100 KB.jpg"]
    run("small.jpg", "90 MB")  # there is no copy, so the only photo stays
    assert (down / "small.jpg").is_file()


def test_names_without_an_ending_and_squares(agent, down):
    for name in ("cv", "cover letter", "terms and conditions"):
        (down / f"{name}.pdf").write_bytes(pdf(name))
    picture(down / "me.jpg", (900, 600))

    def found(said):
        return [f.stem for f in shop.find_files(said, agent.ctx, shop.PDFS)]

    assert found("my cv and my cover letter") == ["cv", "cover letter"]
    assert found("terms and conditions") == ["terms and conditions"]
    done(agent, "crop me.jpg to a square")
    with Image.open(down / "me square.jpg") as im:
        assert im.size == (600, 600)


@pytest.mark.parametrize("said, shown", [
    ("can you glue cv.pdf and letter.pdf together", True),
    ("I need a png version of me.jpg", True),
    ("how many pages does book.pdf have?", False),  # an answer, not a new file
])
def test_what_the_planner_hears_of(said, shown, agent, monkeypatch):
    told = []
    planner = agent.planner
    monkeypatch.setattr(planner, "client", SimpleNamespace(provider="ollama", complete=lambda s, u,
                        **k: told.append(u) or LLMResponse("{}", "ollama", "m")))
    planner._call(said, said)
    assert ("pdf.join" in told[0]) is shown


@pytest.mark.parametrize("said", ["rotate me.jpg by 90 degrees", "password protect cv.pdf"])
def test_what_no_tool_can_do_is_not_called_done(said):
    look = Step(id="s1", tool="files.find", args={"pattern": said.split()[-1]})
    assert left_out(said, [look])


def test_sizes():
    assert [shop.file_size(s) for s in ("100 KB", "100kb", "2 MB", "1.5mb", "0,5 megabytes")] == [
        100_000, 100_000, 2_000_000, 1_500_000, 500_000]
    for said in ("small", "0 KB", ""):
        with pytest.raises(shop.Cannot):
            shop.file_size(said)


def test_a_file_outside_home_is_copied_to_downloads(agent, down, tmp_path):
    photo = picture(tmp_path / "camera" / "DCIM1.jpg")
    tool = get_tool("photos.change")
    args = tool.args(files=[str(photo)], size="200x200")
    result = tool.run(args, agent.ctx)
    assert result.ok and tool.verify(args, result, agent.ctx)
    assert (down / "DCIM1 200x200.jpg").is_file() and len(list(photo.parent.iterdir())) == 1
    assert re.search(r"created ~/Downloads/DCIM1 200x200\.jpg", result.message)
