"""Every file type, made here on the spot: what is read, what is left out, and what is refused."""

import datetime as dt
import io
import zipfile

import pytest
from openpyxl import Workbook
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Inches
from pypdf import PdfReader, PdfWriter

from app.config import ROOT
from app.ingestion import loaders
from app.ingestion.chunker import split_documents
from app.ingestion.loaders import PASSWORD, decode, load_file
from app.ingestion.options import LoadOptions, Unreadable
from app.ingestion.sandbox import DAMAGED, TOO_SLOW, parse_apart
from app.ingestion.tables import separator


@pytest.fixture
def read(tmp_path):
    """read(name, bytes, ...) → (the Documents, the notes)"""
    def run(name: str, content: bytes, **options):
        notes: list[str] = []
        path = tmp_path / name
        path.write_bytes(content)
        return load_file(path, LoadOptions(note=notes.append, **options)), notes

    return run


def passages(documents) -> list[str]:
    return [d.page_content for d in split_documents(documents, 800, 150, "markdown")]


PRICES = "sku;name;price\nS1;Aurora;1.499,00\nS2;Nova;3.999,00\n"


# ---------------------------------------------------------------
# CSV and TSV
# ---------------------------------------------------------------
@pytest.mark.parametrize(("name", "text"), [
    ("p.csv", PRICES), ("p.csv", "sep=;\n" + PRICES), ("p.tsv", PRICES.replace(";", "\t")),
    ("p.csv", PRICES.replace(";", "\t")), ("p.csv", PRICES.replace(";", "|"))])
def test_the_separator_is_found(read, name, text):
    (table,), _ = read(name, text.encode())
    assert table.page_content.splitlines()[0] == "| sku | name | price |"
    assert "| S1 | Aurora | 1.499,00 |" in table.page_content


def test_a_comma_inside_a_quoted_cell_is_not_a_separator():
    assert separator('name,address\nA,"1, High St, Pune"\nB,"2, Low St"\n') == ","


def test_a_small_table_stays_whole_and_says_so(read):
    documents, notes = read("prices.csv", PRICES.encode())
    (passage,) = passages(documents)
    assert passage.startswith("prices (complete table, all 2 rows)\n\n| sku |") and notes == []


def test_a_big_table_is_cut_between_rows_and_never_calls_itself_complete(read):
    rows = "".join(f"S{n},Lamp {n},{n * 10}\n" for n in range(400))
    found = passages(read("prices.csv", ("sku,name,price\n" + rows).encode())[0])
    assert 10 < len(found) < 40  # not one passage per row
    assert all("| sku | name | price |" in p and "part of a larger table" in p for p in found)
    assert not any("complete table" in p for p in found)
    assert sum(p.count("\n| S") for p in found) == 400


def test_rows_past_the_limit_are_left_out_and_noted(read):
    documents, notes = read("p.csv", b"a,b\n" + b"1,x\n" * 50, max_rows=20)
    assert documents[0].page_content.count("| 1 | x |") == 20
    assert notes == ["Only the first 20 rows of p were read."]
    assert "part of a larger table" in passages(documents)[0]  # a cut table isn't complete


def test_long_rows_become_lines_with_their_column_names(read):
    text = "question,answer\n" + f"How do I return it?,{'Pack it well. ' * 60}\n" * 2
    documents, _ = read("faq.csv", text.encode())
    assert [d.metadata["row"] for d in documents] == [1, 2]
    assert documents[0].page_content.startswith("question: How do I return it?\nanswer: Pack it")


@pytest.mark.parametrize(("text", "expected"), [
    ("", []), ("\n\n", []), ("a,b\n", ["t: a, b"]), ("just one line", ["just one line"]),
    ("name\nA\nB\n", ["| name |\n| --- |\n| A |\n| B |"])])
def test_odd_little_tables(read, text, expected):
    assert [d.page_content for d in read("t.csv", text.encode())[0]] == expected


# ---------------------------------------------------------------
# Encodings
# ---------------------------------------------------------------
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_a_file_saved_on_windows_is_read(encoding):
    assert decode("Café Müller – 5 €".encode(encoding)) == "Café Müller – 5 €"


def test_a_longer_text_in_another_alphabet_is_recognised():
    text = "Возврат возможен в течение тридцати дней после доставки заказа. " * 3
    assert decode(text.encode("cp1251")) == text


def test_a_program_renamed_to_txt_is_refused():
    with pytest.raises(Unreadable, match="isn't text"):
        decode(b"MZ\x90\x00\x03\x00\x00\x00" * 50)


def test_hindi_in_utf8_survives(read):
    assert read("a.txt", "वापसी 30 दिन में".encode())[0][0].page_content == "वापसी 30 दिन में"


# ---------------------------------------------------------------
# Excel
# ---------------------------------------------------------------
def workbook(fill) -> bytes:
    book = Workbook()
    fill(book)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_each_sheet_is_a_table_and_cells_read_as_people_see_them(read):
    def fill(book):
        sheet = book.active
        sheet.title = "Prices"
        sheet.append(["Price list 2027"])
        sheet.append([])
        sheet.append(["Lamp", "Price", "Off", "From", "In stock", None])
        sheet.append(["Aurora", 1499.0, 0.15, dt.datetime(2027, 1, 5), True, None])
        sheet.append(["Nova", 39.5, 0, None, False, None])
        sheet["C4"].number_format = "0%"
        book.create_sheet("Shops").append(["City", "Street"])
        book["Shops"].append(["Pune", "MG Road"])

    documents, notes = read("shop.xlsx", workbook(fill))
    prices, shops = documents
    assert prices.page_content == (
        "| Lamp | Price | Off | From | In stock |\n| --- | --- | --- | --- | --- |\n"
        "| Aurora | 1499 | 15% | 2027-01-05 | Yes |\n| Nova | 39.5 | 0 |  | No |")
    assert (prices.metadata["caption"], prices.metadata["section"]) == (
        "Prices Price list 2027", "Prices")
    assert "Pune" in shops.page_content and notes == []


def test_a_hidden_sheet_is_not_read_and_the_owner_is_told(read):
    def fill(book):
        book.active.append(["Lamp", "Price"])
        book.active.append(["Aurora", 1499])
        secret = book.create_sheet("Margins")
        secret.append(["Lamp", "Cost"])
        secret.append(["Aurora", 400])
        secret.sheet_state = "hidden"

    documents, notes = read("shop.xlsx", workbook(fill))
    assert len(documents) == 1 and "400" not in documents[0].page_content
    assert notes == ["Hidden sheets were not read: Margins."]


def test_the_row_limit_counts_the_whole_file(read):
    def fill(book):
        for name in ("A", "B", "C"):
            sheet = book.create_sheet(name)
            for n in range(11):
                sheet.append([f"h{n}", f"{name}{n}x"])
        book.remove(book["Sheet"])

    documents, notes = read("b.xlsx", workbook(fill), max_rows=15)
    assert [d.metadata["section"] for d in documents] == ["A", "B"]
    assert notes[0] == "Only the first 5 rows of B were read." and "sheet C" in notes[1]


# ---------------------------------------------------------------
# PowerPoint
# ---------------------------------------------------------------
def picture(text: str = "", size=(600, 400)) -> bytes:
    image = Image.new("RGB", size, "white")
    ImageDraw.Draw(image).text((40, 40), text, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_slides_with_titles_tables_notes_and_pictures(read):
    show = Presentation()
    slide = show.slides.add_slide(show.slide_layouts[1])
    slide.shapes.title.text = "Delivery"
    slide.placeholders[1].text = "3 to 5 days\nFree above ₹1,999"
    table = slide.shapes.add_table(2, 2, Inches(1), Inches(4), Inches(4), Inches(1)).table
    for n, text in enumerate(("City", "Days", "Delhi", "1")):
        table.cell(n // 2, n % 2).text = text
    slide.notes_slide.notes_text_frame.text = "Mention Diwali"
    slide.shapes.add_picture(io.BytesIO(picture()), Inches(5), Inches(4))
    hidden = show.slides.add_slide(show.slide_layouts[1])
    hidden.shapes.title.text = "Internal"
    hidden.element.set("show", "0")
    buffer = io.BytesIO()
    show.save(buffer)

    documents, notes = read("deck.pptx", buffer.getvalue(), describe=lambda *a: "A map.")
    text, image = documents
    assert text.page_content.startswith("## Delivery\n\n3 to 5 days\nFree above ₹1,999")
    assert "| Delhi | 1 |" in text.page_content and "Speaker notes: Mention Diwali" in (
        text.page_content)
    assert image.page_content == "Figure 1 (page 1): A map."
    assert notes == ["1 hidden slide was not read.",
                     "Speaker notes were read too, so visitors can be told what they say."]


# ---------------------------------------------------------------
# PDF: scans, passwords, limits
# ---------------------------------------------------------------
def scanned(pages: int = 1) -> bytes:
    images = [Image.open(io.BytesIO(picture(f"Page {n}", (900, 1200)))) for n in range(pages)]
    buffer = io.BytesIO()
    images[0].save(buffer, format="PDF", save_all=True, append_images=images[1:])
    return buffer.getvalue()


def test_a_scanned_page_is_copied_out_and_split_like_text(read):
    seen = []

    def describe(image, mime, context):
        seen.append((mime, context, Image.open(io.BytesIO(image)).size))
        return "## Returns\n\n" + "You have 30 days to return a lamp. " * 60

    documents, notes = read("scan.pdf", scanned(), describe=describe)
    (page,) = documents
    assert (page.metadata["content_type"], page.metadata["page"]) == ("text", 0)
    assert seen[0][:2] == ("image/jpeg", "scan.pdf, page 1: a scanned page.")
    assert max(seen[0][2]) > 1024  # sharper than a figure: small print
    assert len(passages(documents)) > 2 and notes == []


def test_without_a_vision_model_the_owner_is_told_about_scans(read):
    _, notes = read("scan.pdf", scanned())
    assert notes == [loaders.SCANS_SKIPPED]


def test_pictures_past_the_limit_cost_nothing(read):
    calls = []
    documents, notes = read("scan.pdf", scanned(4), max_pictures=2,
                            describe=lambda *a: calls.append(1) or "text on the page")
    assert len(calls) == 2
    assert notes == ["Only the first 2 pictures and scanned pages were read."]


def test_pages_past_the_limit_are_noted(read):
    report = (ROOT / "data" / "sample" / "northwind_annual_report_2026.pdf").read_bytes()
    documents, notes = read("r.pdf", report, max_pages=1)
    assert {d.metadata["page"] for d in documents} == {0}
    assert notes == [f"Only the first 1 of {len(PdfReader(io.BytesIO(report)).pages)} "
                     "pages were read."]


def test_a_pdf_with_a_password_says_so(read):
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    writer.encrypt("secret", algorithm="RC4-128")
    buffer = io.BytesIO()
    writer.write(buffer)
    with pytest.raises(Unreadable, match="password"):
        read("a.pdf", buffer.getvalue())


# ---------------------------------------------------------------
# Hostile and broken files
# ---------------------------------------------------------------
def test_an_office_file_with_a_password_says_so(read):
    with pytest.raises(Unreadable, match="password"):
        read("a.xlsx", loaders.OLE + b"\xa1\xb1\x1a\xe1" + b"\x00" * 600)


@pytest.mark.parametrize("name", ["a.docx", "a.xlsx", "a.pptx"])
def test_a_zip_bomb_is_refused_before_it_is_unpacked(read, name):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for n in range(11):
            archive.writestr(f"xl/{n}.xml", b"0" * (10 * 1024 * 1024))
    assert len(buffer.getvalue()) < 200_000
    with pytest.raises(Unreadable, match="too large once unpacked"):
        read(name, buffer.getvalue())


def apart(path, **changed):
    notes: list[str] = []
    limits = {"seconds": 60, "memory_mb": 1500} | changed
    return parse_apart(path, LoadOptions(pictures=True, note=notes.append), **limits), notes


def test_a_file_read_in_its_own_process_comes_back_the_same(tmp_path):
    path = tmp_path / "scan.pdf"
    path.write_bytes(scanned())
    (document,), notes = apart(path)
    (here,) = loaders.parse(path, LoadOptions(pictures=True))
    assert document == here and document.metadata["picture"][:2] == b"\xff\xd8" and notes == []


def test_that_process_gets_none_of_our_keys(monkeypatch):
    seen = {}

    def run(command, **kwargs):
        seen.update(kwargs["env"])
        raise RuntimeError("stop here")

    monkeypatch.setenv("GEMINI_API_KEY", "secret")
    monkeypatch.setenv("DATABASE_URL", "secret")
    monkeypatch.setattr("app.ingestion.sandbox.subprocess.run", run)
    with pytest.raises(RuntimeError, match="stop here"):
        apart(ROOT / "README.md")
    assert "PATH" in {k.upper() for k in seen} and "secret" not in seen.values()


def test_a_file_that_takes_forever_or_crashes_the_reader_fails_alone(tmp_path):
    path = tmp_path / "a.pdf"
    path.write_bytes(b"%PDF-1.7 this is not really a PDF")
    with pytest.raises(Unreadable, match=TOO_SLOW[:30]):
        apart(path, seconds=0.05)
    with pytest.raises(Unreadable, match=DAMAGED[:30]):
        apart(path)


def test_a_reason_from_the_other_process_reaches_the_owner(tmp_path):
    path = tmp_path / "a.xlsx"
    path.write_bytes(loaders.OLE + b"\x00" * 100)
    with pytest.raises(Unreadable, match=PASSWORD[:30]):
        apart(path)


def test_pictures_in_a_word_file_are_described(read):
    from docx import Document as new_docx

    doc = new_docx()
    doc.add_heading("Sizes", 1)
    doc.add_picture(io.BytesIO(picture("chart")))
    buffer = io.BytesIO()
    doc.save(buffer)
    seen = []
    documents, _ = read("sizes.docx", buffer.getvalue(),
                        describe=lambda *a: seen.append(a[2]) or "A size chart.")
    assert [d.metadata["content_type"] for d in documents] == ["text", "image"]
    assert documents[1].page_content == "A size chart." and "Sizes" in seen[0]
