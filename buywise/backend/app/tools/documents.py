"""search_documents: find passages in our documents by meaning (RAG).

Embeddings run on this computer, so searching uses no Gemini quota.
"""

import re
import sqlite3
from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb.config import Settings
from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

from app.models import Passage

COLLECTION = "passages"
# A passage whose heading contains a word from the query moves up by this distance.
HEADING_BONUS = 0.15


@lru_cache(maxsize=1)
def _embedder() -> ONNXMiniLM_L6_V2:
    # The processor gives the same result everywhere, unlike the other providers.
    return ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])


@lru_cache(maxsize=256)
def _embed(query: str) -> tuple[float, ...]:
    """Embed a query once, since each term is searched for several laptops."""
    return tuple(float(x) for x in _embedder()([query])[0])


def open_store(path: Path | None) -> chromadb.ClientAPI:
    settings = Settings(anonymized_telemetry=False)
    if path is None:
        return chromadb.EphemeralClient(settings)
    return chromadb.PersistentClient(str(path), settings)


def index_documents(
    connection: sqlite3.Connection, store: chromadb.ClientAPI, name: str = COLLECTION
) -> int:
    """Replace the index with the passages in the database."""
    if name in [c.name for c in store.list_collections()]:
        store.delete_collection(name)
    collection = store.create_collection(
        name, metadata={"hnsw:space": "cosine"}, embedding_function=_embedder()
    )
    rows = connection.execute("SELECT * FROM chunks JOIN sources USING (source_id)").fetchall()
    if rows:
        collection.add(
            ids=[r["chunk_id"] for r in rows],
            # The title and section tell the model what a passage describes.
            documents=[f"{r['title']}: {r['section']}\n{r['text']}" for r in rows],
            metadatas=[
                {"product_id": r["product_id"] or "", "source_id": r["source_id"]} for r in rows
            ],
        )
    return len(rows)


def search_documents(
    connection: sqlite3.Connection,
    store: chromadb.ClientAPI,
    query: str,
    product_ids: list[str] | None = None,
    limit: int = 6,
    name: str = COLLECTION,
) -> list[Passage]:
    """The closest passages, optionally only for some products."""
    if not query.strip():
        return []
    collection = store.get_collection(name, embedding_function=_embedder())
    found = collection.query(
        query_embeddings=[list(_embed(query))],
        n_results=limit * 4,
        where={"product_id": {"$in": product_ids}} if product_ids else None,
    )
    words = set(re.findall(r"[a-z]{4,}", query.lower()))
    passages = []
    for chunk_id, distance in zip(found["ids"][0], found["distances"][0], strict=True):
        row = connection.execute(
            "SELECT * FROM chunks JOIN sources USING (source_id) WHERE chunk_id = ?", [chunk_id]
        ).fetchone()
        if words & set(re.findall(r"[a-z]{4,}", row["section"].lower())):
            distance -= HEADING_BONUS
        passages.append(Passage(**dict(row), distance=round(distance, 4)))
    return sorted(passages, key=lambda p: p.distance)[:limit]
