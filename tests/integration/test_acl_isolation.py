import pytest

pytestmark = pytest.mark.integration


@pytest.mark.skip(reason="TODO week 5: user in Engineering must never retrieve HR-only chunks")
def test_user_cannot_retrieve_other_groups_documents():
    ...
