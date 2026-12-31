"""Excel and PowerPoint → Documents."""

import datetime as dt
from pathlib import Path

from langchain_core.documents import Document
from openpyxl import load_workbook
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from app.ingestion.options import LoadOptions, base_metadata, picture_document
from app.ingestion.tables import markdown_table, table_documents


# ---------------------------------------------------------------
# Excel
# ---------------------------------------------------------------
def cell_text(cell) -> str:
    """What a person sees in the cell, as far as it can be known."""
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, dt.datetime):
        return value.strftime("%Y-%m-%d" if value.time() == dt.time() else "%Y-%m-%d %H:%M")
    if isinstance(value, dt.date | dt.time):
        return value.isoformat()
    if isinstance(value, int | float):
        percent = "%" in (cell.number_format or "")
        number = round(value * 100 if percent else value, 10)
        text = str(int(number)) if number == int(number) else repr(number)
        return text + ("%" if percent else "")
    return str(value)


def load_xlsx(path: Path, options: LoadOptions) -> list[Document]:
    """Each sheet is a table. Formulas give the value Excel saved last. Hidden sheets are left
    out: whoever hid one didn't mean visitors to read it."""
    book = load_workbook(path, read_only=True, data_only=True)
    documents, left, hidden = [], options.max_rows, []
    try:
        for sheet in book.worksheets:
            if sheet.sheet_state != "visible":
                hidden.append(sheet.title)
                continue
            if left <= 0:
                options.note(f"The sheet {sheet.title} was not read: this file has more than "
                             f"{options.max_rows:,} rows.")
                continue
            sheet.reset_dimensions()  # some programs save the wrong size
            found, rows = table_documents(
                sheet.title, ([cell_text(c) for c in row] for row in sheet.iter_rows()),
                {**base_metadata(path), "section": sheet.title}, max_rows=left,
                note=options.note)
            documents += found
            left -= rows
    finally:
        book.close()
    if hidden:
        options.note(f"Hidden sheets were not read: {', '.join(hidden)}.")
    return documents


# ---------------------------------------------------------------
# PowerPoint
# ---------------------------------------------------------------
def shapes_of(shapes):
    """Every shape, those inside groups too, from top to bottom."""
    for shape in sorted(shapes, key=lambda s: (s.top or 0, s.left or 0)):
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from shapes_of(shape.shapes)
        else:
            yield shape


def load_pptx(path: Path, options: LoadOptions) -> list[Document]:
    """One Document per slide: title, text, tables and speaker notes. Pictures come after."""
    documents, pictures, skipped, notes_read = [], [], 0, False
    meta = base_metadata(path)
    slides = list(Presentation(str(path)).slides)
    if len(slides) > options.max_pages:
        options.note(f"Only the first {options.max_pages} slides were read.")
    for i, slide in enumerate(slides[:options.max_pages]):
        if slide.element.get("show") == "0":
            skipped += 1
            continue
        title = slide.shapes.title
        heading = " ".join(title.text_frame.text.split()) if title is not None else ""
        parts = [f"## {heading}"] if heading else []
        for shape in shapes_of(slide.shapes):
            if title is not None and shape.shape_id == title.shape_id:
                continue
            if shape.has_text_frame:
                lines = [" ".join(p.text.split()) for p in shape.text_frame.paragraphs]
                parts.append("\n".join(filter(None, lines)))
            elif getattr(shape, "has_table", False):
                parts.append(markdown_table([[c.text for c in row.cells]
                                             for row in shape.table.rows]))
            elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                pictures.append((i, heading, shape))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            text = slide.notes_slide.notes_text_frame.text.strip()
            if text:
                parts.append(f"Speaker notes: {text}")
                notes_read = True
        if body := "\n\n".join(filter(None, parts)):
            documents.append(Document(body, metadata={**meta, "page": i}))
    if skipped:
        options.note(f"{skipped} hidden slide{'s were' if skipped > 1 else ' was'} not read.")
    if notes_read:
        options.note("Speaker notes were read too, so visitors can be told what they say.")
    for i, heading, shape in pictures if options.pictures else []:
        document = picture_document(shape.image.blob, {**meta, "page": i},
                                    f"{path.name}, slide {i + 1}: {heading}", options)
        if document is not None:
            documents.append(document)
    return documents
