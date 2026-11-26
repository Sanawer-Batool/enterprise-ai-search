from __future__ import annotations

import re

from enterprise_search.ingestion.parsing import ParsedDoc, parse_markdown

_PART = re.compile(r"^((?:PART|Part)\s+[IV]+)\b\s*[.:—-]?\s*[^.]{0,80}$")
_ITEM = re.compile(r"^(?:Item|ITEM)\s+\d+[A-C]?\s*[.:—-]\s*[^.]{1,160}$")
_ITEM_ROW = re.compile(r"^\|\s*((?:Item|ITEM)\s+\d+[A-C]?)\.?\s*\|\s*([^|]+?)\s*\|\s*$")
_FOOTER = re.compile(r"^.{0,60}\|\s*\d{4} Form 10-K\s*\|\s*\d+\s*$")


def extract_main_document(raw: str) -> str | None:
    match = re.search(r"<DOCUMENT>\s*<TYPE>10-K[^\s<]*", raw, re.IGNORECASE)
    if not match:
        return None
    end = raw.find("</DOCUMENT>", match.end())
    return raw[match.start() : end if end != -1 else len(raw)]


def _body(block: str) -> tuple[str, bool]:
    lower = block.lower()
    start, end = lower.find("<html"), lower.rfind("</html>")
    if start != -1 and end != -1:
        return block[start : end + 7], True
    text_start = block.find("<TEXT>")
    return block[text_start + 6 :] if text_start != -1 else block, False


def _clean_cells(cells: list[str]) -> list[str]:
    cleaned: list[str] = []
    for cell in cells:
        cell = re.sub(r"\s+", " ", cell.replace("\xa0", " ")).strip()
        if cell in ("", "$"):
            continue
        if cell in (")", "%", ")%") and cleaned:
            cleaned[-1] += cell
            continue
        cleaned.append(cell)
    return cleaned


def _table_to_md(table) -> str:
    rows = []
    for tr in table.find_all("tr"):
        cells = _clean_cells([cell.get_text(" ", strip=True) for cell in tr.find_all(["td", "th"])])
        if cells:
            rows.append([cell.replace("|", "/") for cell in cells])
    if not rows:
        return ""
    if len(rows) == 1 and len(rows[0]) == 1:
        return rows[0][0]
    lines = ["| " + " | ".join(row) + " |" for row in rows]
    separator = "|" + "|".join(["---"] * len(rows[0])) + "|"
    return "\n".join([lines[0], separator, *lines[1:]])


def html_to_markdown(html: str) -> str:
    from bs4 import BeautifulSoup, NavigableString

    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "head", "ix:header"]):
        tag.extract()
    for tag in soup.find_all(style=re.compile(r"display:\s*none", re.IGNORECASE)):
        tag.extract()
    for table in soup.find_all("table"):
        table.replace_with(NavigableString(f"\n\n{_table_to_md(table)}\n\n"))
    for tag in soup.find_all("br"):
        tag.replace_with(NavigableString("\n"))
    for tag in soup.find_all(["p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6"]):
        tag.append(NavigableString("\n\n"))
    text = soup.get_text("").replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def add_headings(markdown: str) -> str:
    output = []
    part = None
    for line in markdown.split("\n"):
        stripped = line.strip()
        if _FOOTER.match(stripped):
            continue
        item_row = _ITEM_ROW.match(stripped)
        if item_row:
            output.append(f"## {item_row.group(1)}. {item_row.group(2)}")
        elif len(stripped) <= 200 and _PART.match(stripped):
            if stripped != part:
                output.append(f"# {stripped}")
                part = stripped
        elif len(stripped) <= 200 and _ITEM.match(stripped):
            output.append(f"## {stripped}")
        else:
            output.append(line)
    return "\n".join(output)


def parse_sec_submission(data: bytes, fallback_title: str) -> ParsedDoc:
    raw = data.decode("utf-8", errors="replace")
    block = extract_main_document(raw)
    if block is None:
        raise ValueError("no 10-K document found in submission")

    header = raw[:30000]
    company = re.search(r"COMPANY CONFORMED NAME:\s*(.+)", header)
    period = re.search(r"CONFORMED PERIOD OF REPORT:\s*(\d{4})(\d{2})(\d{2})", header)
    title = f"{company.group(1).strip() if company else fallback_title} 10-K"
    if period:
        title += f" (period ending {period.group(1)}-{period.group(2)}-{period.group(3)})"

    body, is_html = _body(block)
    markdown = html_to_markdown(body) if is_html else body
    markdown = f"---\ntitle: {title}\n---\n{add_headings(markdown)}"
    return parse_markdown(markdown, fallback_title)
