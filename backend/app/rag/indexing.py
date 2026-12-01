"""
RAG indexing for cross-meeting semantic search.

Transcripts are chunked (simple sliding window over sentences/words —
good enough for meeting transcripts which are conversational rather than
structured prose), embedded with OpenAI's embeddings API, and upserted
into Qdrant with organization_id as a payload field so search/chat can
never leak across tenants.

Embeddings are deliberately computed remotely rather than with a local
Sentence-Transformers model: that pulls in PyTorch, which needs more RAM
than Render's free 512MB instance has, so loading it killed the whole API
process (the browser saw a 502 with no CORS headers, i.e. "Failed to
fetch") the first time anyone indexed a meeting or asked a question.
"""

import uuid
from functools import lru_cache

from openai import AsyncOpenAI
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qmodels

from app.core.config import get_settings

settings = get_settings()

# New collection name (the old one held 384-dim local-model vectors, which
# cannot be mixed with OpenAI's 1536-dim ones). Meetings indexed before this
# change are re-indexed with the "Re-run analysis" button.
COLLECTION_NAME = "meeting_chunks_openai_v1"
EMBEDDING_MODEL_NAME = "text-embedding-3-small"
EMBEDDING_DIM = 1536
EMBED_BATCH_SIZE = 64
CHUNK_SIZE_WORDS = 200
CHUNK_OVERLAP_WORDS = 40
# Payload fields we filter on. Qdrant Cloud rejects a filter on any field
# without an explicit payload index, so each one needs creating up front.
FILTERABLE_FIELDS = ("organization_id", "meeting_id")


@lru_cache
def get_embedding_client() -> AsyncOpenAI:
    if not settings.OPENAI_API_KEY:
        raise RuntimeError(
            "OPENAI_API_KEY is not set. It is required for cross-meeting search "
            "(text embeddings), even when LLM_PROVIDER=groq."
        )
    return AsyncOpenAI(api_key=settings.OPENAI_API_KEY)


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embeds texts with OpenAI, in batches, preserving input order."""
    client = get_embedding_client()
    vectors: list[list[float]] = []
    for i in range(0, len(texts), EMBED_BATCH_SIZE):
        batch = texts[i : i + EMBED_BATCH_SIZE]
        response = await client.embeddings.create(model=EMBEDDING_MODEL_NAME, input=batch)
        vectors.extend(item.embedding for item in sorted(response.data, key=lambda d: d.index))
    return vectors


@lru_cache
def get_qdrant_client() -> AsyncQdrantClient:
    return AsyncQdrantClient(url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY)


def chunk_text(
    text: str, chunk_size: int = CHUNK_SIZE_WORDS, overlap: int = CHUNK_OVERLAP_WORDS
) -> list[str]:
    words = text.split()
    if not words:
        return []
    chunks = []
    start = 0
    while start < len(words):
        end = start + chunk_size
        chunks.append(" ".join(words[start:end]))
        if end >= len(words):
            break
        start = end - overlap
    return chunks


async def ensure_collection_exists() -> None:
    client = get_qdrant_client()
    collections = await client.get_collections()
    if not any(c.name == COLLECTION_NAME for c in collections.collections):
        await client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=qmodels.VectorParams(
                size=EMBEDDING_DIM, distance=qmodels.Distance.COSINE
            ),
        )

    # Searching filters on organization_id (so one company never sees
    # another's meetings) and deleting filters on meeting_id. Newer Qdrant
    # Cloud clusters reject a filter on a field with no payload index
    # ("Index required but not found ..."), and storing the field in each
    # point's payload does NOT create one. Checked on every call (not only
    # at creation) so a collection created before a field was added -- or
    # before this fix shipped -- gets fixed automatically.
    info = await client.get_collection(COLLECTION_NAME)
    indexed_fields = set((info.payload_schema or {}).keys())
    for field in FILTERABLE_FIELDS:
        if field not in indexed_fields:
            await client.create_payload_index(
                collection_name=COLLECTION_NAME,
                field_name=field,
                field_schema=qmodels.PayloadSchemaType.KEYWORD,
            )


async def delete_meeting_chunks(meeting_id: str) -> None:
    """Removes every indexed chunk of one meeting (used when a meeting is
    deleted, so it can no longer show up in "Ask across meetings")."""
    await ensure_collection_exists()
    client = get_qdrant_client()
    await client.delete(
        collection_name=COLLECTION_NAME,
        points_selector=qmodels.FilterSelector(
            filter=qmodels.Filter(
                must=[
                    qmodels.FieldCondition(
                        key="meeting_id", match=qmodels.MatchValue(value=meeting_id)
                    )
                ]
            )
        ),
    )


async def index_meeting_transcript(
    meeting_id: str, organization_id: str, title: str, transcript_text: str
) -> int:
    """Chunks and indexes a meeting transcript. Returns the number of chunks indexed."""
    if not transcript_text.strip():
        return 0

    await ensure_collection_exists()
    client = get_qdrant_client()

    chunks = chunk_text(transcript_text)
    if not chunks:
        return 0

    embeddings = await embed_texts(chunks)

    points = [
        qmodels.PointStruct(
            id=str(uuid.uuid4()),
            vector=embedding,
            payload={
                "meeting_id": meeting_id,
                "organization_id": organization_id,
                "meeting_title": title,
                "chunk_index": idx,
                "text": chunk,
            },
        )
        for idx, (chunk, embedding) in enumerate(zip(chunks, embeddings, strict=True))
    ]

    await client.upsert(collection_name=COLLECTION_NAME, points=points)
    return len(points)


async def search_meeting_chunks(query: str, organization_id: str, limit: int = 8) -> list[dict]:
    """Semantic search scoped to one organization. Returns ranked chunk payloads."""
    await ensure_collection_exists()
    client = get_qdrant_client()

    query_vector = (await embed_texts([query]))[0]

    results = await client.search(
        collection_name=COLLECTION_NAME,
        query_vector=query_vector,
        query_filter=qmodels.Filter(
            must=[
                qmodels.FieldCondition(
                    key="organization_id", match=qmodels.MatchValue(value=organization_id)
                )
            ]
        ),
        limit=limit,
    )
    return [
        {
            "meeting_id": r.payload["meeting_id"],
            "meeting_title": r.payload["meeting_title"],
            "text": r.payload["text"],
            "score": r.score,
        }
        for r in results
    ]