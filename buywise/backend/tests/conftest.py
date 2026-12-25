from datetime import date
from pathlib import Path

import pytest
from app.config import CHROMA_DIR
from app.data.build import connect, ensure_built, fill
from app.data.catalog import read_catalog
from app.tools.documents import index_documents, open_store
from app.tools.products import load_laptops

TODAY = date(2026, 12, 26)


@pytest.fixture(scope="session")
def db():
    connection = connect(":memory:")
    fill(connection, read_catalog())
    yield connection
    connection.close()


@pytest.fixture(scope="session")
def laptops(db):
    return load_laptops(db, TODAY)


@pytest.fixture(scope="session")
def by_id(laptops):
    return {laptop.variant_id: laptop for laptop in laptops}


@pytest.fixture(scope="session")
def store():
    """The app's own index. It is rebuilt only when the data has changed."""
    ensure_built()
    return open_store(CHROMA_DIR)


@pytest.fixture(scope="session")
def synthetic():
    """The invented catalog used by tests 6 and 8, with its document index."""
    connection = connect(":memory:")
    fill(connection, read_catalog(Path(__file__).parent / "synthetic" / "data"))
    client = open_store(None)
    index_documents(connection, client, "synthetic")
    yield connection, client
    connection.close()
