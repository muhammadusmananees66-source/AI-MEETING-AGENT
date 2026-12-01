from typing import Literal

from pydantic import BaseModel

from app.agents.base import BaseAgent
from app.agents.state import MeetingAgentState


class QualityOutput(BaseModel):
    open_questions: list[str] = []
    sentiment: Literal["positive", "neutral", "negative", "mixed"] = "neutral"


class QualityAgent(BaseAgent):
    name = "quality_agent"
    output_schema = QualityOutput
    system_prompt = """You are a meeting-quality analyst.
Given a meeting transcript, identify: (1) open questions raised that were not
resolved by the end of the meeting, and (2) the overall sentiment of the
discussion. Respond with ONLY a JSON object:
{"open_questions": string[], "sentiment": "positive"|"neutral"|"negative"|"mixed"}"""

    def apply(self, state: MeetingAgentState, validated: QualityOutput) -> MeetingAgentState:
        return {
            **state,
            "open_questions": validated.open_questions,
            "sentiment": validated.sentiment,
        }
