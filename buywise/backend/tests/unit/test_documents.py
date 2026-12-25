import pytest
from app.tools.documents import search_documents


@pytest.mark.parametrize(
    ("query", "product", "expected"),
    [
        ("battery capacity", "lenovo-slim3-15irh10", "50Wh"),
        ("laptop weight", "asus-vivobook-s14-s3407ca", "1.40 kg"),
        ("how heavy is it", "lenovo-slim3-15iru8", "1.62 kg"),
        ("which ports does it have", "hp-15-fd1052ne", "HDMI"),
        ("can I add more memory", "lenovo-thinkpad-e14-g7", "Memory Slots"),
        ("military grade durability testing", "lenovo-loq-15ahp9", "MIL-STD"),
    ],
)
def test_finds_the_right_passage(db, store, query, product, expected):
    passages = search_documents(db, store, query, [product])
    assert passages
    assert all(p.product_id == product for p in passages)
    assert any(expected.lower() in p.text.lower() for p in passages)


def test_product_is_found_without_a_filter(db, store):
    passages = search_documents(db, store, "ThinkPad E14 battery", limit=5)
    assert passages[0].product_id == "lenovo-thinkpad-e14-g7"


def test_passage_says_where_it_came_from(db, store):
    passage = search_documents(db, store, "battery", ["lenovo-slim3-15irh10"])[0]
    assert passage.url.startswith("https://") and passage.publisher and passage.section


def test_empty_query_returns_nothing(db, store):
    assert search_documents(db, store, "  ") == []
