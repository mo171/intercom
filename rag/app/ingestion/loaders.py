"""Step 1 of ingestion: read files into LangChain Documents (text + metadata).

Parsing quality decides answer quality: if a table comes out as a jumble of words, no retriever
or prompt can fix it later. So every reader does two things:

1. Extract CLEAN text: no scripts, menus or footers, and tables kept as tables.
2. Keep the STRUCTURE as Markdown headings (# Title, ## Section). The chunker uses them to split
   by section and to label each chunk.

Every Document has a `content_type`:

    text    a page, a slide, a section, or a scanned page that a vision model copied out
    table   a Markdown table with its caption
    image   a vision model's description of a picture: it is found through those words

A reader never calls a model. It collects the pictures, and `describe_pictures` sends them on:
so reading can happen in a locked-down process (sandbox.py) that has no keys.

Anything left out (rows past the limit, hidden sheets...) is said through `options.note`.
"""

import zipfile
from collections.abc import Callable
from pathlib import Path

import pdfplumber
import pypdfium2
from bs4 import BeautifulSoup
from charset_normalizer import from_bytes
from docx import Document as open_docx
from docx.table import Table
from langchain_core.documents import Document
from pypdf import PdfReader

from app.ingestion.office import load_pptx, load_xlsx
from app.ingestion.options import (
    LoadOptions,
    Unreadable,
    base_metadata,
    picture_document,
)
from app.ingestion.tables import clean, csv_rows, markdown_table, table_documents

PASSWORD = "This file is password-protected. Remove the password and upload it again."
TOO_BIG_INSIDE = "This file is too large once unpacked. Split it into smaller files."
SCANS_SKIPPED = "Scanned pages were not read."
MAX_UNPACKED = 100 * 1024 * 1024  # an Office file is a zip: a tiny one can unpack to gigabytes
MAX_PARTS = 5_000
OLE = b"\xd0\xcf\x11\xe0"  # an old Office file, or a new one with a password
SCAN_TEXT = 20  # a page with fewer characters and a picture on it is a scan


def decode(data: bytes) -> str:
    """Text in whatever encoding it was saved. UTF-8 first: other encodings never look like it."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        # A handful of accents is too little to tell encodings apart: then it is Windows' own
        found = from_bytes(data).best() if sum(b > 127 for b in data) >= 20 else None
        text = str(found) if found is not None else data.decode("cp1252", errors="replace")
    if text.count("\x00") > len(text) / 100:
        raise Unreadable("This file isn't text. It may be damaged, or have the wrong ending.")
    return text.replace("\x00", "")


# ---------------------------------------------------------------
# One loader per file type. Each one: (Path, LoadOptions) → list[Document]
# ---------------------------------------------------------------
def load_text(path: Path, options: LoadOptions) -> list[Document]:
    """Markdown or plain text: the whole file as one Document."""
    return [Document(page_content=decode(path.read_bytes()), metadata=base_metadata(path))]


def load_pdf(path: Path, options: LoadOptions) -> list[Document]:
    """Text per page (page numbers for citations), then tables, then pictures. A scanned page is
    a picture of text: it is copied out by the vision model."""
    reader, meta = PdfReader(path), base_metadata(path)
    if reader.is_encrypted and not reader.decrypt(""):
        raise Unreadable(PASSWORD)
    total = len(reader.pages)
    if total > options.max_pages:
        options.note(f"Only the first {options.max_pages} of {total} pages were read.")
    count = min(total, options.max_pages)
    if options.pdf_parser == "layout":
        pages, tables = pdf_pages_and_tables(path, meta, count)
    else:  # tables come out as loose words
        pages, tables = [Document(reader.pages[i].extract_text() or "",
                                  metadata={**meta, "page": i}) for i in range(count)], []
    with_table = {d.metadata["page"] for d in tables}
    scans = {i for i, page in enumerate(pages) if len(page.page_content.strip()) < SCAN_TEXT
             and i not in with_table and has_picture(reader.pages[i])}
    if scans and not options.pictures:
        options.note(SCANS_SKIPPED)
    copied = pdf_scans(path, meta, sorted(scans), options) if options.pictures else {}
    pages = [copied.get(i, page) for i, page in enumerate(pages)]
    documents = pages + tables
    if options.pictures:
        documents += pdf_pictures(reader, path, meta, pages, scans, options)
    return documents


def has_picture(page) -> bool:
    try:
        return len(page.images) > 0
    except Exception:  # noqa: BLE001 - a format pypdf can't list is still a picture
        return True


def pdf_scans(path: Path, meta: dict, scans: list[int],
              options: LoadOptions) -> dict[int, Document]:
    """The scanned pages, as pictures sharp enough to read."""
    found = {}
    pdf = pypdfium2.PdfDocument(path)
    try:
        for i in scans:
            image = pdf[i].render(scale=2).to_pil()
            document = picture_document(image, {**meta, "page": i},
                                        f"{path.name}, page {i + 1}: a scanned page.", options,
                                        scan=True)
            if document is not None:
                found[i] = document
    finally:
        pdf.close()
    return found


def caption_above(page, top: float) -> str:
    """The line just above a table: usually its caption ("Table 1: Revenue by region")."""
    if top < 2:
        return ""
    lines = (page.crop((0, max(0, top - 30), page.width, top)).extract_text() or "").splitlines()
    return lines[-1].strip() if lines else ""


def pdf_pages_and_tables(path: Path, meta: dict,
                         count: int) -> tuple[list[Document], list[Document]]:
    """pdfplumber reads where every character is, so it can find tables by their layout.

    Each table becomes a Markdown table in its OWN Document (content_type "table"),
    and the page text is read WITHOUT the table's characters, so nothing appears twice.
    """
    pages, tables = [], []
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages[:count]):
            found = page.find_tables()
            boxes = [table.bbox for table in found]

            def outside_tables(obj, boxes=boxes) -> bool:
                if obj.get("object_type") != "char":
                    return True
                x, y = (obj["x0"] + obj["x1"]) / 2, (obj["top"] + obj["bottom"]) / 2
                return not any(x0 <= x <= x1 and top <= y <= bottom
                               for x0, top, x1, bottom in boxes)

            text = page.filter(outside_tables).extract_text() or ""
            pages.append(Document(page_content=text, metadata={**meta, "page": i}))
            for table in found:
                rows = [[cell or "" for cell in row] for row in table.extract()]
                if len(rows) < 2:
                    continue  # a single line in a box is not a table
                number = len(tables) + 1
                caption = caption_above(page, table.bbox[1])
                if not caption.lower().startswith("table"):
                    caption = f"Table {number}" + (f": {caption}" if caption else "")
                tables.append(Document(
                    page_content=f"{caption}\n\n{markdown_table(rows)}",
                    metadata={**meta, "page": i, "content_type": "table", "table": number}))
            page.close()  # frees what it remembers about the page
    return pages, tables


def pdf_pictures(reader: PdfReader, path: Path, meta: dict, pages: list[Document],
                 scans: set[int], options: LoadOptions) -> list[Document]:
    """Every picture in the PDF, with the words around it."""
    documents = []
    for i, page in enumerate(pages):
        if i in scans:
            continue
        try:
            pictures = [picture.data for picture in reader.pages[i].images]
        except Exception:  # noqa: BLE001 - an exotic picture format: the text still counts
            continue
        for data in pictures:
            document = picture_document(
                data, {**meta, "page": i},
                f"{path.name}, page {i + 1}. The page says:\n{page.page_content[:1500]}", options)
            if document is not None:
                documents.append(document)
    return documents


def load_image(path: Path, options: LoadOptions) -> list[Document]:
    """A picture on its own (.png, .jpg): its description is the document."""
    if not options.pictures:
        return []
    document = picture_document(path.read_bytes(), base_metadata(path),
                                f"An image file named {path.name}.", options)
    return [document] if document is not None else []


def describe_pictures(documents: list[Document], options: LoadOptions) -> list[Document]:
    """Pictures → words, by the vision model. One it calls decorative is dropped."""
    result, figures = [], 0
    for document in documents:
        meta = dict(document.metadata)
        picture = meta.pop("picture", None)
        if picture is None:
            result.append(document)
            continue
        mime, context = meta.pop("mime"), meta.pop("context")
        text = options.describe(picture, mime, context).strip() if options.describe else ""
        if not text:
            continue
        if meta["content_type"] == "image" and "page" in meta:
            figures += 1
            meta["figure"] = figures
            text = f"Figure {figures} (page {meta['page'] + 1}): {text}"
        result.append(Document(text, metadata=meta))
    return result


def load_docx(path: Path, options: LoadOptions) -> list[Document]:
    """Word: headings become # lines, tables become Markdown tables, in reading order."""
    doc = open_docx(path)
    parts = []
    for block in doc.iter_inner_content():  # paragraphs AND tables, in document order
        if isinstance(block, Table):
            parts.append(markdown_table([[c.text for c in row.cells] for row in block.rows]))
            continue
        text = block.text.strip()
        if not text:
            continue
        style = block.style.name if block.style is not None else ""
        if style == "Title":
            parts.append(f"# {text}")
        elif style.startswith("Heading ") and style[-1].isdigit():
            parts.append(f"{'#' * (int(style[-1]) + 1)} {text}")  # Heading 1 → ## (Title is #)
        elif style.startswith("List"):
            parts.append(f"- {text}")
        else:
            parts.append(text)

    title = doc.core_properties.title or path.stem
    text = "\n\n".join(parts)
    documents = [Document(page_content=text, metadata={**base_metadata(path), "title": title})]
    images = [rel.target_part.blob for rel in doc.part.rels.values()
              if rel.reltype.endswith("/image") and not rel.is_external] if options.pictures else []
    for blob in images:
        picture = picture_document(blob, base_metadata(path),
                                   f"{path.name}: {title}. It begins with:\n{text[:800]}", options)
        if picture is not None:
            documents.append(picture)
    return documents


HTML_NOISE = ["script", "style", "nav", "header", "footer", "aside", "form", "noscript"]
HTML_BLOCKS = ["h1", "h2", "h3", "h4", "p", "li", "table"]


def load_html(path: Path, options: LoadOptions) -> list[Document]:
    """HTML: drop menus/scripts/footers, keep headings, paragraphs, lists and tables."""
    soup = BeautifulSoup(path.read_bytes(), "html.parser")  # it reads the page's charset
    title = clean(soup.title.get_text()) if soup.title else path.stem
    for tag in soup(HTML_NOISE):
        tag.decompose()  # remove the element and everything inside it

    parts = []
    for el in (soup.body or soup).find_all(HTML_BLOCKS):
        if el.find_parent(["table", "li"]):
            continue  # already included as part of its table or list item
        if el.name == "table":
            rows = [[cell.get_text(" ") for cell in tr.find_all(["th", "td"])]
                    for tr in el.find_all("tr")]
            parts.append(markdown_table(rows))
        elif el.name.startswith("h"):
            parts.append(f"{'#' * int(el.name[1])} {clean(el.get_text(' '))}")
        elif text := clean(el.get_text(" ")):
            parts.append(f"- {text}" if el.name == "li" else text)

    metadata = {**base_metadata(path), "title": title}
    return [Document(page_content="\n\n".join(parts), metadata=metadata)]


def load_csv(path: Path, options: LoadOptions) -> list[Document]:
    """A table. TSV files are always cut at tabs; in a CSV the separator is found."""
    rows = csv_rows(decode(path.read_bytes()), "\t" if path.suffix.lower() == ".tsv" else None)
    return table_documents(path.stem, rows, base_metadata(path), max_rows=options.max_rows,
                           note=options.note)[0]


# ---------------------------------------------------------------
# The registry: file extension → reader.
# Supporting a new format = write one function + add one line here.
# ---------------------------------------------------------------
LOADERS: dict[str, Callable[[Path, LoadOptions], list[Document]]] = {
    ".md": load_text,
    ".txt": load_text,
    ".pdf": load_pdf,
    ".docx": load_docx,
    ".xlsx": load_xlsx,
    ".pptx": load_pptx,
    ".html": load_html,
    ".htm": load_html,
    ".csv": load_csv,
    ".tsv": load_csv,
    ".png": load_image,
    ".jpg": load_image,
    ".jpeg": load_image,
}
SUPPORTED = set(LOADERS)
OFFICE = {".docx", ".xlsx", ".pptx"}
PLAIN = {".md", ".txt", ".csv", ".tsv"}  # no parser to attack: read without the sandbox
OLD_FORMATS = {".doc": ".docx", ".xls": ".xlsx", ".ppt": ".pptx"}


def check_office(path: Path) -> None:
    """An Office file is a zip of XML files. Look at its list before unpacking anything."""
    with path.open("rb") as file:
        if file.read(4) == OLE:
            raise Unreadable(PASSWORD)
    with zipfile.ZipFile(path) as archive:
        parts = archive.infolist()
        if len(parts) > MAX_PARTS or sum(part.file_size for part in parts) > MAX_UNPACKED:
            raise Unreadable(TOO_BIG_INSIDE)


def parse(path: Path, options: LoadOptions) -> list[Document]:
    """Read one file, without any model. Pictures are still pictures."""
    suffix = path.suffix.lower()
    loader = LOADERS.get(suffix)
    if loader is None:
        raise ValueError(f"Unsupported file type: {path.name} (supported: {sorted(SUPPORTED)})")
    if suffix in OFFICE:
        check_office(path)
    return loader(path, options)


def load_file(path: Path, options: LoadOptions | None = None,
              read: Callable[[Path, LoadOptions], list[Document]] = parse) -> list[Document]:
    """One supported file. `read`: `parse`, or `sandbox.parse_apart`, in a process of its own."""
    options = options or LoadOptions()
    if path.suffix.lower() in PLAIN:
        read = parse
    return describe_pictures(read(path, options), options)


def load_path(path: str | Path, options: LoadOptions | None = None,
              read: Callable[[Path, LoadOptions], list[Document]] = parse) -> list[Document]:
    """A single file, or every supported file inside a folder (including sub-folders)."""
    path = Path(path)
    if path.is_file():
        return load_file(path, options, read)
    if not path.is_dir():
        raise FileNotFoundError(f"No such file or folder: {path}")
    files = sorted(p for p in path.rglob("*") if p.suffix.lower() in SUPPORTED)
    return [doc for file in files for doc in load_file(file, options, read)]
