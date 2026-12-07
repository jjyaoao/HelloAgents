"""Shared fixtures for memory tests.

Qdrant and the embedding model are external services.  The tests below only
exercise the SQLite-backed bookkeeping, so both are replaced with in-process
stubs before an EpisodicMemory instance is created.
"""
import pytest

import hello_agents.memory.storage.qdrant_store as qdrant_store
import hello_agents.memory.types.episodic as episodic_module


class StubEmbedder:
    dimension = 8

    def encode(self, text):
        return [0.0] * 8


class StubVectorStore:
    def __init__(self):
        self.added = []
        self.deleted = []
        self.fail_delete = False

    def add_vectors(self, vectors, metadata, ids=None, **kwargs):
        self.added.append({"vectors": vectors, "metadata": metadata, "ids": ids})

    def delete_memories(self, ids):
        if self.fail_delete:
            raise RuntimeError("qdrant unavailable")
        self.deleted.extend(ids)
        return True

    def search_similar(self, **kwargs):
        return []

    def get_collection_stats(self):
        return {"store_type": "stub"}


@pytest.fixture
def vector_store(monkeypatch):
    store = StubVectorStore()
    monkeypatch.setattr(episodic_module, "get_text_embedder", lambda: StubEmbedder())
    monkeypatch.setattr(episodic_module, "get_dimension", lambda default=384: 8)
    monkeypatch.setattr(
        qdrant_store.QdrantConnectionManager,
        "get_instance",
        classmethod(lambda cls, **kwargs: store),
    )
    return store
