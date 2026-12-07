from app.rag.indexing import chunk_text


def test_chunk_text_empty_string_returns_no_chunks():
    assert chunk_text("") == []


def test_chunk_text_short_text_returns_single_chunk():
    text = "This is a short meeting transcript."
    chunks = chunk_text(text, chunk_size=200, overlap=40)
    assert len(chunks) == 1
    assert chunks[0] == text


def test_chunk_text_long_text_produces_overlapping_chunks():
    words = [f"word{i}" for i in range(500)]
    text = " ".join(words)
    chunks = chunk_text(text, chunk_size=200, overlap=40)

    assert len(chunks) > 1
    # Overlap: last 40 words of chunk N should appear at the start of chunk N+1
    first_chunk_words = chunks[0].split()
    second_chunk_words = chunks[1].split()
    assert first_chunk_words[-40:] == second_chunk_words[:40]


def test_chunk_text_covers_all_words():
    words = [f"word{i}" for i in range(450)]
    text = " ".join(words)
    chunks = chunk_text(text, chunk_size=200, overlap=40)

    all_chunked_words = set()
    for chunk in chunks:
        all_chunked_words.update(chunk.split())

    assert all_chunked_words == set(words)
