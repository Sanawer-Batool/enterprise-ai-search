import pytest

pytestmark = pytest.mark.integration


@pytest.mark.skip(reason="TODO week 2: ingest same file twice -> no duplicate chunks")
def test_reingesting_same_file_creates_no_duplicates():
    ...


@pytest.mark.skip(reason="TODO week 2: delete source file -> its chunks disappear from the index")
def test_deleted_document_is_removed_from_index():
    ...
