"""
Cross-meeting chat: retrieve relevant transcript chunks for the asking
organization, then ask the LLM to answer using only that retrieved context
(reducing hallucination and keeping answers grounded in what was actually
said, with citations back to the source meeting).
"""

from openai import AsyncOpenAI
from pydantic import BaseModel

from app.core.config import get_settings
from app.rag.indexing import search_meeting_chunks

settings = get_settings()

CHAT_SYSTEM_PROMPT = """You answer questions about a company's past meetings
using ONLY the transcript excerpts provided below. If the excerpts don't
contain the answer, say so plainly rather than guessing. When you do answer,
mention which meeting(s) the information came from."""


class ChatSource(BaseModel):
    meeting_id: str
    meeting_title: str
    excerpt: str


class ChatAnswer(BaseModel):
    answer: str
    sources: list[ChatSource]


async def answer_question(question: str, organization_id: str) -> ChatAnswer:
    chunks = await search_meeting_chunks(question, organization_id, limit=8)

    if not chunks:
        return ChatAnswer(
            answer="I couldn't find any relevant past meetings to answer that.",
            sources=[],
        )

    context_block = "\n\n".join(f"[Meeting: {c['meeting_title']}]\n{c['text']}" for c in chunks)

    # Same provider switch the agents use (app/agents/graph.py). This used
    # to be hardcoded to OpenAI, so with LLM_PROVIDER=groq every chat
    # question failed on a missing OPENAI_API_KEY.
    if settings.LLM_PROVIDER == "groq":
        client = AsyncOpenAI(api_key=settings.GROQ_API_KEY, base_url=settings.GROQ_BASE_URL)
    else:
        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    response = await client.chat.completions.create(
        model=settings.LLM_MODEL,
        temperature=0.2,
        messages=[
            {"role": "system", "content": CHAT_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Meeting excerpts:\n\n{context_block}\n\nQuestion: {question}",
            },
        ],
    )
    answer_text = response.choices[0].message.content or ""

    return ChatAnswer(
        answer=answer_text,
        sources=[
            ChatSource(
                meeting_id=c["meeting_id"],
                meeting_title=c["meeting_title"],
                excerpt=c["text"][:300],
            )
            for c in chunks
        ],
    )