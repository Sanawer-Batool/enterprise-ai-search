import pytest

from enterprise_search.connectors.postgres_products import (
    PostgresProductsConnector,
    render_product,
)
from enterprise_search.ingestion.parsing import parse_document

SUBMISSION = """<SEC-HEADER>
COMPANY CONFORMED NAME:\t\t\tAcme Corp
CONFORMED PERIOD OF REPORT:\t20230930
</SEC-HEADER>
<DOCUMENT>
<TYPE>EX-21
<TEXT>ignore me</TEXT>
</DOCUMENT>
<DOCUMENT>
<TYPE>10-K
<TEXT>
<html><body>
<div style="display:none"><ix:header>HIDDEN</ix:header></div>
<div>PART I</div>
<div>Item 1A. Risk Factors</div>
<p>We face <span>many</span> risks.</p>
<table><tr><td>Revenue</td><td>$</td><td>1,000</td><td>$</td><td>(5</td><td>)</td></tr>
<tr><td>Cost</td><td>$</td><td>400</td></tr></table>
</body></html>
</TEXT>
</DOCUMENT>"""

PRODUCT_COLUMNS = [
    "parent_asin",
    "title",
    "store",
    "main_category",
    "price",
    "average_rating",
    "rating_number",
    "categories",
    "features",
    "description",
    "details",
]


def product_row(asin, price=9.99):
    return (
        asin,
        "USB Cable",
        "Acme",
        "Electronics",
        price,
        4.5,
        10,
        ["Electronics", "Cables"],
        ["Fast charging"],
        ["A sturdy cable."],
        {"Color": "Black"},
    )


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows
        self.description = [(column,) for column in PRODUCT_COLUMNS]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, *args):
        pass

    def fetchall(self):
        return self.rows


class FakeConn:
    def __init__(self, rows):
        self.rows = rows

    def cursor(self):
        return FakeCursor(self.rows)

    def commit(self):
        pass


class StubAcl:
    def groups_for(self, doc_id):
        return ["Product"]


def test_pdf_dispatch_uses_docling_markdown(monkeypatch):
    from enterprise_search.ingestion import pdf as pdf_module

    monkeypatch.setattr(
        pdf_module,
        "pdf_to_markdown",
        lambda data: "# Policy\n\n<!-- image -->\n\nBody text.\n",
    )
    doc = parse_document("gdpr/GDPR.pdf", b"%PDF")
    assert doc.title == "Policy"
    assert doc.sections[0].blocks[0].text == "Body text."


def test_clean_pdf_markdown_fixes_eurlex_artifacts():
    from enterprise_search.ingestion.pdf import clean_pdf_markdown

    md = (
        "## ▼B\n\n## Article 32\n\n## Security of processing\n\n"
        "implemen\xad tation of measures.\n\n## Article 33\n\nNotification text.\n"
    )
    out = clean_pdf_markdown(md)
    assert "▼B" not in out and "\xad" not in out
    assert "## Article 32 — Security of processing" in out
    assert "implementation of measures." in out
    assert "## Article 33" in out


def test_sec_submission_parses_main_10k_items_and_tables():
    pytest.importorskip("bs4")
    doc = parse_document("ACME/10-K/0001", SUBMISSION.encode(), fmt=".sec")
    assert "Acme Corp" in doc.title and "2023-09-30" in doc.title
    risk_sections = [
        section for section in doc.sections if section.path == ["PART I", "Item 1A. Risk Factors"]
    ]
    assert len(risk_sections) == 1
    assert "We face many risks." in [block.text for block in risk_sections[0].blocks]
    assert any(
        block.kind == "table" and "| Revenue | 1,000 | (5) |" in block.text
        for section in doc.sections
        for block in section.blocks
    )
    assert not any("HIDDEN" in block.text for section in doc.sections for block in section.blocks)


def test_sec_headings_uppercase_items_repeated_part_and_footers():
    pytest.importorskip("bs4")
    from enterprise_search.ingestion.sec import add_headings

    md = (
        "PART II\n\nITEM 7. MANAGEMENT'S DISCUSSION\n\nbody\n\n"
        "Apple Inc. | 2025 Form 10-K | 30\n\nPART II\n\nmore body\n"
    )
    out = add_headings(md).split("\n")
    assert out.count("# PART II") == 1
    assert "## ITEM 7. MANAGEMENT'S DISCUSSION" in out
    assert not any("Form 10-K" in line for line in out)


def test_render_product_is_one_section_with_key_fields():
    product = dict(zip(PRODUCT_COLUMNS, product_row("B1"), strict=True))
    markdown = render_product(product)
    assert markdown.startswith("# USB Cable")
    assert "Price: 9.99" in markdown
    assert "Color: Black" in markdown
    assert "Features:" in markdown
    assert "\n## " not in markdown

    no_price = dict(zip(PRODUCT_COLUMNS, product_row("B1", price=None), strict=True))
    assert "Price:" not in render_product(no_price)


def test_products_update_and_delete_detection():
    conn = FakeConn([product_row("B1"), product_row("B2")])
    connector = PostgresProductsConnector(conn, StubAcl())
    refs = connector.scan()
    assert [ref.doc_id for ref in refs] == ["products:B1", "products:B2"]
    known = {ref.doc_id: ref.version for ref in refs}

    conn.rows = [product_row("B1", price=19.99)]
    plan = connector.plan(known)
    assert [ref.doc_id for ref in plan.updated] == ["products:B1"]
    assert plan.deleted == ["products:B2"]
    assert connector.get_permissions("products:B1") == ["Product"]


def test_products_partial_scan_never_deletes():
    connector = PostgresProductsConnector(FakeConn([product_row("B1")]), StubAcl(), max_docs=1)
    assert connector.is_partial
    assert connector.plan({"products:zzz": "v"}).deleted == []
