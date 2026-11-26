from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath


@dataclass
class Block:
    text: str
    kind: str = "text"  # text | code | table


@dataclass
class Section:
    path: list[str]
    blocks: list[Block] = field(default_factory=list)


@dataclass
class ParsedDoc:
    title: str
    sections: list[Section]


# ---------- Markdown ----------
_FRONT = re.compile(r"\A(?:---|\+\+\+)\s*\n(.*?)\n(?:---|\+\+\+)\s*\n", re.DOTALL)
_TITLE = re.compile(r"""^\s*title\s*[:=]\s*["']?(.*?)["']?\s*$""", re.MULTILINE)
_SHORTCODE_TEXT = re.compile(r'\{\{[<%][^>%]*?\btext="([^"]+)"[^>%]*?[>%]\}\}')
_SHORTCODE = re.compile(r"\{\{[<%].*?[>%]\}\}", re.DOTALL)
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")


def clean_shortcodes(text: str) -> str:
    text = _SHORTCODE_TEXT.sub(r"\1", text)
    return _SHORTCODE.sub("", text)


def _md_blocks(lines: list[str]) -> list[Block]:
    blocks: list[Block] = []
    para: list[str] = []

    def flush() -> None:
        if para:
            blocks.append(Block("\n".join(para).strip()))
            para.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        fence = _FENCE.match(line)
        if fence:
            flush()
            mark = fence.group(1)
            code = [line]
            i += 1
            while i < len(lines):
                code.append(lines[i])
                closing = lines[i].strip().startswith(mark)
                i += 1
                if closing:
                    break
            blocks.append(Block("\n".join(code), "code"))
            continue
        if line.lstrip().startswith("|"):
            flush()
            tbl = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                tbl.append(lines[i])
                i += 1
            blocks.append(Block("\n".join(tbl), "table"))
            continue
        if line.strip():
            para.append(line)
        else:
            flush()
        i += 1
    flush()
    return [b for b in blocks if b.text.strip()]


def parse_markdown(raw: str, fallback_title: str) -> ParsedDoc:
    text = raw.replace("\r\n", "\n")
    title: str | None = None
    m = _FRONT.match(text)
    if m:
        t = _TITLE.search(m.group(1))
        if t and t.group(1).strip():
            title = t.group(1).strip()
        text = text[m.end() :]
    text = clean_shortcodes(text)

    stack: list[tuple[int, str]] = []
    sections = [Section(path=[])]
    buf: list[str] = []
    in_fence, mark = False, ""

    def close_section() -> None:
        sections[-1].blocks = _md_blocks(buf)
        buf.clear()

    for line in text.split("\n"):
        f = _FENCE.match(line)
        if f:
            if not in_fence:
                in_fence, mark = True, f.group(1)
            elif line.strip().startswith(mark):
                in_fence = False
            buf.append(line)
            continue
        h = None if in_fence else _HEADING.match(line)
        if h:
            close_section()
            level, heading = len(h.group(1)), h.group(2).strip()
            if title is None and level == 1:
                title = heading
            stack = [(lvl, t) for lvl, t in stack if lvl < level] + [(level, heading)]
            sections.append(Section(path=[t for _, t in stack]))
        else:
            buf.append(line)
    close_section()
    return ParsedDoc(title or fallback_title, [s for s in sections if s.blocks])


# ---------- reStructuredText ----------
_ADORN = re.compile(r"^([=\-~^\"'`#*+:._])\1{2,}\s*$")
_RST_TABLE = re.compile(r"^(\+[-=]|\|)|^=+(\s+=+)+\s*$")
_RST_CODE = re.compile(r"\.\. (code-block|sourcecode|doctest|highlight)::")
_RST_LABEL = re.compile(r"\.\. _[^:]+:\s*$")


def _rst_kind(lines: list[str], merged: bool) -> str:
    first = lines[0]
    if _RST_TABLE.match(first):
        return "table"
    if _RST_CODE.match(first) or first.startswith(">>>"):
        return "code"
    if merged and not first.startswith(".. "):
        return "code"  # literal block after a paragraph ending in '::'
    return "text"


def _rst_blocks(lines: list[str]) -> list[Block]:
    groups: list[list[str]] = []
    cur: list[str] = []
    for line in lines:
        if line.strip():
            cur.append(line)
        elif cur:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)

    blocks: list[Block] = []
    cur_lines: list[str] | None = None
    merged, open_ = False, False

    def emit() -> None:
        if cur_lines:
            text = "\n".join(cur_lines).strip()
            if text:
                blocks.append(Block(text, _rst_kind(cur_lines, merged)))

    for g in groups:
        if len(g) == 1 and _RST_LABEL.match(g[0]):
            continue
        indented = g[0].startswith((" ", "\t"))
        if cur_lines is not None and open_ and indented:
            cur_lines.extend([""] + g)
            merged = True
            continue
        emit()
        cur_lines, merged = list(g), False
        open_ = g[0].startswith(".. ") or g[-1].rstrip().endswith("::")
    emit()
    return blocks


def parse_rst(raw: str, fallback_title: str) -> ParsedDoc:
    lines = raw.replace("\r\n", "\n").split("\n")
    levels: dict[str, int] = {}
    stack: list[str] = []
    sections = [Section(path=[])]
    buf: list[str] = []
    title: str | None = None
    i = 0
    while i < len(lines):
        line = lines[i]
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        nxt2 = lines[i + 2] if i + 2 < len(lines) else ""
        heading, style, step = None, "", 1
        if (
            _ADORN.match(line)
            and nxt.strip()
            and _ADORN.match(nxt2)
            and nxt2[0] == line[0]
            and len(nxt2.rstrip()) >= len(nxt.strip())
            and not _ADORN.match(nxt)
        ):
            heading, style, step = nxt.strip(), "over" + line[0], 3
        elif (
            line.strip()
            and not line.startswith((" ", "\t"))
            and not _ADORN.match(line)
            and _ADORN.match(nxt)
            and len(nxt.rstrip()) >= len(line.rstrip())
        ):
            heading, style, step = line.strip(), nxt[0], 2
        if heading is None:
            buf.append(line)
            i += 1
            continue
        sections[-1].blocks = _rst_blocks(buf)
        buf = []
        level = levels.setdefault(style, len(levels) + 1)
        del stack[level - 1 :]
        stack.append(heading)
        if title is None:
            title = heading
        sections.append(Section(path=list(stack)))
        i += step
    sections[-1].blocks = _rst_blocks(buf)
    return ParsedDoc(title or fallback_title, [s for s in sections if s.blocks])


# ---------- dispatcher ----------
def parse_document(key: str, data: bytes, fmt: str | None = None) -> ParsedDoc:
    p = PurePosixPath(key)
    stem = p.parent.name if p.stem == "_index" and p.parent.name else p.stem
    suffix = (fmt or p.suffix).lower()
    if suffix == ".pdf":
        from enterprise_search.ingestion import pdf as pdf_mod

        md = pdf_mod.clean_pdf_markdown(pdf_mod.pdf_to_markdown(data))
        return parse_markdown(md, stem)
    if suffix == ".sec":
        from enterprise_search.ingestion.sec import parse_sec_submission

        return parse_sec_submission(data, stem)

    text = data.decode("utf-8", errors="replace")
    if suffix == ".md":
        return parse_markdown(text, stem)
    if suffix == ".rst":
        return parse_rst(text, stem)
    raise NotImplementedError(f"no parser for {suffix or key!r}")
