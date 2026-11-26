from __future__ import annotations

import re
from dataclasses import dataclass

from enterprise_search.ingestion.parsing import ParsedDoc, Section
from enterprise_search.ingestion.tokens import TokenCounter


@dataclass(frozen=True)
class RawChunk:
    text: str
    token_count: int
    section_path: list[str]
    is_table: bool


_BORDER = re.compile(r"^(\+[-=+]+\+|=+(\s+=+)*)\s*$")
_MD_SEP = re.compile(r"^\s*\|?[\s:|-]+\|?\s*$")

_SPLITTERS = {
    "text": [
        lambda s: re.split(r"(?<=[.!?]\s)", s),
        lambda s: s.splitlines(keepends=True),
        lambda s: re.split(r"(?<=\s)", s),
    ],
    "code": [
        lambda s: s.splitlines(keepends=True),
        lambda s: re.split(r"(?<=\s)", s),
    ],
}


def _pack(parts: list[str], count: TokenCounter, target: int) -> list[str]:
    pieces: list[str] = []
    cur: list[str] = []
    tok = 0
    for p in parts:
        t = count(p)
        if cur and tok + t > target:
            pieces.append("".join(cur))
            cur, tok = [], 0
        cur.append(p)
        tok += t
    if cur:
        pieces.append("".join(cur))
    return pieces


def _split_oversized(
    text: str, kind: str, count: TokenCounter, target: int, level: int = 0
) -> list[str]:
    levels = _SPLITTERS[kind]
    if count(text) <= target or level >= len(levels):
        return [text.strip()]
    parts = levels[level](text)
    if len(parts) <= 1:
        return _split_oversized(text, kind, count, target, level + 1)
    out: list[str] = []
    for piece in _pack(parts, count, target):
        out.extend(_split_oversized(piece, kind, count, target, level + 1))
    return [p for p in out if p]


def _table_header_len(lines: list[str]) -> int:
    if len(lines) > 1 and "-" in lines[1] and _MD_SEP.match(lines[1]):
        return 2
    if len(lines) > 2 and _BORDER.match(lines[0]) and _BORDER.match(lines[2]):
        return 3
    return 0


def _split_table(text: str, count: TokenCounter, cap: int) -> list[str]:
    lines = text.split("\n")
    h = _table_header_len(lines)
    header, rows = lines[:h], lines[h:]
    base = count("\n".join(header)) if header else 0
    pieces: list[str] = []
    cur: list[str] = []
    tok = base
    for row in rows:
        t = count(row)
        if cur and tok + t > cap:
            pieces.append("\n".join(header + cur))
            cur, tok = [], base
        cur.append(row)
        tok += t
    if cur:
        pieces.append("\n".join(header + cur))
    return pieces


def _chunk_section(
    sec: Section,
    count: TokenCounter,
    target: int,
    overlap: int,
    keep_tables: bool,
    table_max_tokens: int = 1000,
) -> list[RawChunk]:
    units: list[tuple[str, str, int]] = []  # (text, kind, tokens)
    for b in sec.blocks:
        t = count(b.text)
        if b.kind == "table" and keep_tables and t > table_max_tokens:
            for piece in _split_table(b.text, count, table_max_tokens):
                units.append((piece, "table", count(piece)))
        elif t <= target or (b.kind == "table" and keep_tables):
            units.append((b.text, b.kind, t))
        else:
            kind = "code" if b.kind == "code" else "text"
            for piece in _split_oversized(b.text, kind, count, target):
                units.append((piece, kind, count(piece)))

    out: list[RawChunk] = []
    cur: list[tuple[str, str, int]] = []
    cur_tok, fresh = 0, 0

    def make(text: str, is_table: bool) -> RawChunk:
        return RawChunk(text, count(text), list(sec.path), is_table)

    def flush(carry_ok: bool) -> None:
        nonlocal cur, cur_tok, fresh
        if fresh > 0:
            out.append(make("\n\n".join(u[0] for u in cur), False))
        last = cur[-1] if cur else None
        if carry_ok and fresh > 0 and last and last[1] == "text" and last[2] <= overlap:
            cur, cur_tok = [last], last[2]
        else:
            cur, cur_tok = [], 0
        fresh = 0

    for text, kind, tok in units:
        if kind == "table":
            flush(carry_ok=False)
            out.append(make(text, True))
            continue
        if cur and cur_tok + tok > target:
            flush(carry_ok=True)
        cur.append((text, kind, tok))
        cur_tok += tok
        fresh += 1
    flush(carry_ok=False)
    return out


def chunk_parsed(
    doc: ParsedDoc,
    count: TokenCounter,
    target_tokens: int = 400,
    overlap_tokens: int = 50,
    keep_tables_whole: bool = True,
    table_max_tokens: int = 1000,
) -> list[RawChunk]:
    out: list[RawChunk] = []
    for sec in doc.sections:
        out.extend(
            _chunk_section(
                sec, count, target_tokens, overlap_tokens, keep_tables_whole, table_max_tokens
            )
        )
    return out
