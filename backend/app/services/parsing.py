from dataclasses import dataclass
from io import BytesIO
from threading import Lock
from zipfile import ZipFile

import pymupdf
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph


_pdf_lock = Lock()


@dataclass(frozen=True)
class Section:
    label: str
    text: str


class DocumentError(ValueError):
    pass


def pdf_sections(contents: bytes) -> list[Section]:
    with _pdf_lock, pymupdf.open(stream=contents, filetype="pdf") as document:
        if not document.is_pdf:
            raise DocumentError("This file is not a PDF.")
        if document.needs_pass:
            raise DocumentError("This PDF is password-protected.")
        if len(document) > 100:
            raise DocumentError("PDFs must have 100 pages or fewer.")
        return [
            Section(f"Page {number}", page.get_text(sort=True).strip())
            for number, page in enumerate(document, start=1)
        ]


def docx_sections(contents: bytes) -> list[Section]:
    with ZipFile(BytesIO(contents)) as archive:
        entries = archive.infolist()
        if len(entries) > 2_000 or sum(entry.file_size for entry in entries) > 30 * 1024**2:
            raise DocumentError("This Word file exceeds the unpacked size limit.")

    document = Document(BytesIO(contents))
    sections = []
    paragraph_number = 0
    table_number = 0
    for block in document.iter_inner_content():
        if isinstance(block, Paragraph):
            paragraph_number += 1
            sections.append(Section(f"Paragraph {paragraph_number}", block.text.strip()))
        elif isinstance(block, Table):
            table_number += 1
            for row_number, row in enumerate(block.rows, start=1):
                cells = [cell.text.strip() for cell in row.cells]
                sections.append(Section(f"Table {table_number}, row {row_number}", " | ".join(filter(None, cells))))
    return sections


def extract_sections(file_type: str, contents: bytes) -> list[Section]:
    sections = pdf_sections(contents) if file_type == "pdf" else docx_sections(contents)
    sections = [section for section in sections if section.text]
    if not sections:
        raise DocumentError("No selectable text was found. Upload a text-based PDF or DOCX.")
    if sum(len(section.text) for section in sections) > 500_000:
        raise DocumentError("This document exceeds the extracted text limit.")
    return sections
