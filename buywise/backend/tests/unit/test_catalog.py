import copy

import pytest
from app.data.build import InvalidCatalog, build, connect, fill
from app.data.catalog import numbers_in, read_catalog, validate
from app.data.chunker import MAX_WORDS, split_document


@pytest.fixture(scope="module")
def original():
    return read_catalog()


@pytest.fixture
def catalog(original):
    return copy.deepcopy(original)


def test_real_data_is_valid(catalog):
    assert validate(catalog) == []
    assert len(catalog.variants) >= 10


def test_every_laptop_has_an_offer(catalog):
    assert {o["variant_id"] for o in catalog.offers} == {v["variant_id"] for v in catalog.variants}


def test_invented_value_is_rejected(catalog):
    spec = next(s for s in catalog.specs if s["attribute"] == "weight_kg")
    spec["value"] = "1.11"
    assert any("does not match the quote" in e for e in validate(catalog))


def test_invented_quote_is_rejected(catalog):
    catalog.specs[0]["quote"] = "words that no source contains"
    assert any("the quote is not in" in e for e in validate(catalog))


def test_changed_price_is_rejected(catalog):
    catalog.offers[0]["price_egp"] = "19999"
    assert any("Price when checked" in e for e in validate(catalog))


@pytest.mark.parametrize(
    ("table", "column", "value", "message"),
    [
        ("specs", "source_id", "nowhere", "the quote is not in"),
        ("specs", "attribute", "smell", "unknown attribute"),
        ("specs", "unit", "stone", "expected"),
        ("offers", "checked", "2999-01-01", "bad or future date"),
        ("offers", "stock", "maybe", "unknown stock"),
        ("sources", "url", "http://example.com", "https"),
        ("products", "category", "toaster", "unknown category"),
        ("variants", "product_id", "nothing", "unknown product"),
    ],
)
def test_bad_rows_are_rejected(catalog, table, column, value, message):
    getattr(catalog, table)[0][column] = value
    assert any(message in e for e in validate(catalog))


def test_invalid_catalog_never_reaches_the_database(catalog):
    catalog.offers[0]["price_egp"] = "1"
    connection = connect(":memory:")
    with pytest.raises(InvalidCatalog):
        fill(connection, catalog)


def test_build_writes_all_tables(tmp_path, catalog):
    connection = connect(build(db_path=tmp_path / "test.db"))

    def count(table):
        return connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    assert count("variants") == len(catalog.variants)
    assert count("specs") == len(catalog.specs)
    assert count("offers") == len(catalog.offers)
    assert count("chunks") > len(catalog.documents)
    connection.close()


def test_different_store_prices_are_both_kept(catalog):
    connection = connect(":memory:")
    fill(connection, catalog)
    rows = connection.execute(
        "SELECT price_egp FROM offers WHERE variant_id = 'fd1052ne-u7-16-512'"
    ).fetchall()
    assert len({r["price_egp"] for r in rows}) == 2


def test_numbers_in():
    assert numbers_in("42,999 EGP and 1.59 kg") == {42999, 1.59}


def test_passages_fit_the_embedding_model_and_keep_all_text(catalog):
    for source_id, document in catalog.documents.items():
        chunks = split_document(source_id, document)
        assert len({c.chunk_id for c in chunks}) == len(chunks)
        joined = " ".join(" ".join(c.text for c in chunks).split())
        for line in document.splitlines():
            if line.strip() and not line.startswith(("#", "<!--")) and len(line.split()) < 50:
                assert " ".join(line.split()) in joined
        assert max(len(c.text.split()) for c in chunks) <= MAX_WORDS * 1.25


def test_passage_keeps_page_and_section(catalog):
    chunks = split_document("x", catalog.documents["psref-slim3-15irh10"])
    battery = next(c for c in chunks if "50Wh Rechargeable" in c.text)
    assert battery.page == 3
    assert "Battery" in battery.section
