"""Embeds a repo's chunks into an in-memory Chroma collection, using Chroma's bundled local embedding model."""
from __future__ import annotations

import uuid
from pathlib import Path

import chromadb
from chromadb.config import Settings
from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import ONNXMiniLM_L6_V2

from mcp_servers.fs_git_server import Repo
from rag.chunker import chunk_file

EMBED = ONNXMiniLM_L6_V2()  # Chroma's default model; its default wrapper reloads the model on every call
CLIENT = chromadb.EphemeralClient(Settings(anonymized_telemetry=False))  # shared: creating one per thread crashes
MAX_BYTES = 200_000  # bigger files are nearly always data or generated code


def build_index(root: str | Path) -> chromadb.Collection:
    repo = Repo(root)
    collection = CLIENT.create_collection(f"repo-{uuid.uuid4().hex}", metadata={"hnsw:space": "cosine"}, embedding_function=EMBED)
    chunks = []
    for path in repo.list_files().splitlines():
        if (repo.root / path).stat().st_size > MAX_BYTES:
            continue
        try:
            chunks += chunk_file(path, repo.read_file(path))
        except UnicodeDecodeError:
            continue  # binary file
    for i in range(0, len(chunks), 1000):  # Chroma caps the size of one add
        batch = chunks[i : i + 1000]
        collection.add(
            ids=[str(i + n) for n in range(len(batch))],
            documents=[f"{c.path}\n{c.text}" for c in batch],  # the path is part of what a query can match
            metadatas=[{"path": c.path, "start": c.start, "end": c.end} for c in batch],
        )
    return collection
