"""Finds the chunks closest in meaning to a query."""
from __future__ import annotations

import chromadb

from rag.chunker import Chunk


def retrieve(index: chromadb.Collection, query: str, k: int = 5) -> list[Chunk]:
    if not index.count():
        return []
    r = index.query(query_texts=[query], n_results=min(k, index.count()))
    return [Chunk(m["path"], m["start"], m["end"], d.split("\n", 1)[1]) for m, d in zip(r["metadatas"][0], r["documents"][0])]


def format_chunks(chunks: list[Chunk]) -> str:
    return "\n\n".join(f"--- {c.path}:{c.start}-{c.end}\n{c.text}" for c in chunks)
