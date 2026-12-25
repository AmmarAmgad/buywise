"""Build the SQLite database and the document index from the checked files.

Run `python -m app.data.build` from the backend folder.
"""

import hashlib
import sqlite3
from pathlib import Path

from app.config import CHROMA_DIR, DATA_DIR, DB_PATH
from app.data.catalog import Catalog, read_catalog, validate
from app.data.chunker import split_document

SCHEMA = Path(__file__).with_name("schema.sql")


class InvalidCatalog(ValueError):
    pass


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _insert(connection: sqlite3.Connection, table: str, rows: list[dict]) -> None:
    if not rows:
        return
    columns = list(rows[0])
    marks = ", ".join("?" for _ in columns)
    connection.executemany(
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({marks})",
        [[row[c] for c in columns] for row in rows],
    )


def fill(connection: sqlite3.Connection, catalog: Catalog) -> None:
    errors = validate(catalog)
    if errors:
        raise InvalidCatalog("\n".join(errors))
    connection.executescript(SCHEMA.read_text(encoding="utf-8"))
    with connection:
        _insert(connection, "products", catalog.products)
        _insert(connection, "variants", catalog.variants)
        _insert(
            connection,
            "sources",
            [{**s, "product_id": s["product_id"] or None} for s in catalog.sources],
        )
        _insert(connection, "specs", catalog.specs)
        _insert(
            connection,
            "offers",
            [{**o, "warranty_months": o["warranty_months"] or None} for o in catalog.offers],
        )
        for source_id, document in catalog.documents.items():
            _insert(connection, "chunks", [vars(c) for c in split_document(source_id, document)])


def build(data_dir: Path = DATA_DIR, db_path: Path = DB_PATH) -> Path:
    """Write a new database beside the old one, then swap it in."""
    catalog = read_catalog(data_dir)
    temporary = db_path.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    connection = connect(temporary)
    try:
        fill(connection, catalog)
    finally:
        connection.close()
    temporary.replace(db_path)
    return db_path


def fingerprint(data_dir: Path = DATA_DIR) -> str:
    """Changes whenever a data file, or the code that prepares it, changes."""
    digest = hashlib.sha256()
    code = Path(__file__).parent
    files = [*sorted(data_dir.rglob("*.csv")), *sorted(data_dir.rglob("*.md"))]
    for path in [*files, code / "chunker.py", code.parent / "tools" / "documents.py", SCHEMA]:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def ensure_built() -> bool:
    """Rebuild the database and document index if the data changed. True if rebuilt."""
    from app.tools.documents import index_documents, open_store

    marker = CHROMA_DIR / "fingerprint.txt"
    current = fingerprint()
    if DB_PATH.exists() and marker.exists() and marker.read_text() == current:
        return False
    marker.unlink(missing_ok=True)
    connection = connect(build())
    try:
        index_documents(connection, open_store(CHROMA_DIR))
    finally:
        connection.close()
    marker.write_text(current)
    return True


if __name__ == "__main__":
    print("Built" if ensure_built() else "Already up to date")
