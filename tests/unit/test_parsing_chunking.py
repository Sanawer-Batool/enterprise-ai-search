from enterprise_search.ingestion.chunking import chunk_parsed
from enterprise_search.ingestion.parsing import parse_markdown, parse_rst


def count(t: str) -> int:
    return len(t.split())


def test_markdown_title_and_shortcodes():
    raw = '---\ntitle: My Page\n---\nIntro with {{< glossary_tooltip text="Pod" term_id="pod" >}} here.\n'
    doc = parse_markdown(raw, "fallback")
    assert doc.title == "My Page"
    assert "Intro with Pod here." in doc.sections[0].blocks[0].text


def test_markdown_section_paths():
    md = "# Top\n\nintro\n\n## Sub\n\nbody\n\n### Deep\n\ndeep body\n\n## Other\n\nx\n"
    doc = parse_markdown(md, "f")
    assert doc.title == "Top"
    assert [s.path for s in doc.sections] == [
        ["Top"],
        ["Top", "Sub"],
        ["Top", "Sub", "Deep"],
        ["Top", "Other"],
    ]


def test_heading_inside_code_fence_is_ignored():
    md = "# T\n\n```bash\n# not a heading\nls\n```\n"
    doc = parse_markdown(md, "f")
    assert len(doc.sections) == 1
    assert doc.sections[0].blocks[0].kind == "code"


def test_table_is_kept_whole_in_own_chunk():
    md = "# T\n\nbefore\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\nafter\n"
    chunks = chunk_parsed(parse_markdown(md, "f"), count, 400, 50)
    tables = [c for c in chunks if c.is_table]
    assert len(chunks) == 3
    assert len(tables) == 1 and "| 1 | 2 |" in tables[0].text


def test_oversized_paragraph_is_split_under_target():
    para = " ".join(f"Sentence number {i} is here." for i in range(200))
    chunks = chunk_parsed(parse_markdown("# T\n\n" + para + "\n", "f"), count, 100, 0)
    assert len(chunks) > 1
    assert all(c.token_count <= 100 for c in chunks)
    assert all(c.section_path == ["T"] for c in chunks)


def test_oversized_table_split_with_header_repeated():
    rows = "\n".join(f"| r{i} | {'x ' * 20}|" for i in range(100))
    md = f"# T\n\n| a | b |\n|---|---|\n{rows}\n"
    chunks = chunk_parsed(parse_markdown(md, "f"), count, 400, 50, True, table_max_tokens=200)
    assert len(chunks) > 1 and all(c.is_table for c in chunks)
    assert all(c.text.startswith("| a | b |\n|---|---|") for c in chunks)
    assert all(c.token_count <= 200 for c in chunks)


def test_long_list_without_periods_is_split():
    items = "\n".join(f"- item {i} " + "word " * 10 for i in range(100))
    chunks = chunk_parsed(parse_markdown("# T\n\n" + items + "\n", "f"), count, 100, 0)
    assert len(chunks) > 1
    assert all(c.token_count <= 100 for c in chunks)


def test_overlap_repeats_last_block():
    paras = [" ".join(f"p{i}w{j}" for j in range(30)) for i in range(6)]
    md = "# T\n\n" + "\n\n".join(paras) + "\n"
    chunks = chunk_parsed(parse_markdown(md, "f"), count, 100, 40)
    assert len(chunks) >= 2
    assert chunks[0].text.split("\n\n")[-1] == chunks[1].text.split("\n\n")[0]


def test_chunking_is_deterministic():
    md = "# T\n\n" + "\n\n".join(f"para {i} " * 40 for i in range(10))
    doc = parse_markdown(md, "f")
    assert chunk_parsed(doc, count, 100, 20) == chunk_parsed(doc, count, 100, 20)


def test_rst_heading_levels_by_first_use():
    rst = (
        "Title\n=====\n\nIntro text.\n\nSection A\n---------\n\nBody A.\n\n"
        "Sub\n^^^\n\nDeep body.\n\nSection B\n---------\n\nBody B.\n"
    )
    doc = parse_rst(rst, "f")
    assert doc.title == "Title"
    assert [s.path for s in doc.sections] == [
        ["Title"],
        ["Title", "Section A"],
        ["Title", "Section A", "Sub"],
        ["Title", "Section B"],
    ]


def test_rst_literal_block_stays_together():
    rst = "Title\n=====\n\nExample::\n\n    x = 1\n\n    y = 2\n\nAfter text.\n"
    blocks = parse_rst(rst, "f").sections[0].blocks
    assert len(blocks) == 2
    assert blocks[0].kind == "code" and "y = 2" in blocks[0].text
    assert blocks[1].text == "After text."
