from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.core.rate_limit import limiter
from app.models.user import User
from app.rag.chat import ChatAnswer, answer_question

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


@router.post("", response_model=ChatAnswer)
@limiter.limit("20/minute")
async def chat(
    request: Request, payload: ChatRequest, current_user: User = Depends(get_current_user)
) -> ChatAnswer:
    return await answer_question(payload.question, str(current_user.organization_id))
