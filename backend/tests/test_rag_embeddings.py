from types import SimpleNamespace

import pytest

from app.rag import indexing


class _FakeEmbeddings:
    def __init__(self):
        self.calls: list[list[str]] = []

    async def create(self, model, input):
        self.calls.append(list(input))
        # Return out of order to prove ordering is restored from `index`.
        data = [SimpleNamespace(index=i, embedding=[float(i)]) for i in range(len(input))]
        return SimpleNamespace(data=list(reversed(data)))


async def test_embed_texts_batches_and_preserves_order(monkeypatch):
    fake = _FakeEmbeddings()
    monkeypatch.setattr(indexing, "get_embedding_client", lambda: SimpleNamespace(embeddings=fake))
    monkeypatch.setattr(indexing, "EMBED_BATCH_SIZE", 2)

    vectors = await indexing.embed_texts(["a", "b", "c"])

    assert fake.calls == [["a", "b"], ["c"]]
    assert vectors == [[0.0], [1.0], [0.0]]


def test_embedding_client_requires_openai_key(monkeypatch):
    indexing.get_embedding_client.cache_clear()
    monkeypatch.setattr(indexing.settings, "OPENAI_API_KEY", None)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        indexing.get_embedding_client()
    indexing.get_embedding_client.cache_clear()
