from datetime import date

import pytest
from app.data.build import connect, fill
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
def store(db):
    client = open_store(None)
    index_documents(db, client)
    return client
