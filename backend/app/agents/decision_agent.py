from pydantic import BaseModel

from app.agents.base import BaseAgent
from app.agents.state import MeetingAgentState


class DecisionOutput(BaseModel):
    decisions: list[str] = []


class DecisionAgent(BaseAgent):
    name = "decision_agent"
    output_schema = DecisionOutput
    system_prompt = """You are a decision-extraction specialist.
Given a meeting transcript, list every concrete decision that was explicitly
made (not proposed, not discussed-but-unresolved). Respond with ONLY a JSON
object: {"decisions": string[]}. If no decisions were made, return an empty
list. Never invent decisions that weren't stated."""

    def apply(self, state: MeetingAgentState, validated: DecisionOutput) -> MeetingAgentState:
        return {**state, "decisions": validated.decisions}
