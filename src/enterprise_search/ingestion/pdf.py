from __future__ import annotations

import io
import re
from functools import lru_cache

_AMEND = re.compile(r"^[ \t]*(?:#{1,6}[ \t]*)?[▼►◄][A-Z]*\d*[ \t]*$", re.MULTILINE)
_ARTICLE = re.compile(r"^(?:#{1,6}\s+)?\**(Article\s+\d+[a-z]?)\**\s*$")
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


@lru_cache(maxsize=1)
def _converter():
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions()
    options.do_ocr = False
    options.do_table_structure = True
    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=options),
        }
    )


def pdf_to_markdown(data: bytes) -> str:
    from docling.datamodel.base_models import DocumentStream

    result = _converter().convert(DocumentStream(name="doc.pdf", stream=io.BytesIO(data)))
    return result.document.export_to_markdown()


def clean_pdf_markdown(md: str) -> str:
    md = md.replace("<!-- image -->", "")
    md = re.sub(r"\xad[ \t]*", "", md)
    md = _AMEND.sub("", md)
    lines = md.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        match = _ARTICLE.match(lines[i].strip())
        if match:
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            heading = _HEADING.match(lines[j].strip()) if j < len(lines) else None
            if heading:
                out.append(f"{heading.group(1)} {match.group(1)} — {heading.group(2)}")
                i = j + 1
                continue
            out.append(f"## {match.group(1)}")
            i += 1
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)
