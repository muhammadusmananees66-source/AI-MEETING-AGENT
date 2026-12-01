from pydantic import BaseModel, Field

from app.agents.base import BaseAgent
from app.agents.state import MeetingAgentState


class SummaryOutput(BaseModel):
    executive_summary: str = Field(min_length=1)


class SummarizationAgent(BaseAgent):
    name = "summarization_agent"
    output_schema = SummaryOutput
    system_prompt = """You are a meeting summarization specialist.
Given a meeting transcript, write a 3-5 sentence executive summary covering
what the meeting was about and its overall outcome. Respond with ONLY a JSON
object: {"executive_summary": string}. No markdown fences, no extra keys."""

    def apply(self, state: MeetingAgentState, validated: SummaryOutput) -> MeetingAgentState:
        return {**state, "executive_summary": validated.executive_summary}
