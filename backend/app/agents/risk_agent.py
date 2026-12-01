from pydantic import BaseModel

from app.agents.base import BaseAgent
from app.agents.state import MeetingAgentState


class RiskOutput(BaseModel):
    risks: list[str] = []


class RiskAgent(BaseAgent):
    name = "risk_agent"
    output_schema = RiskOutput
    system_prompt = """You are a risk and blocker identification specialist.
Given a meeting transcript, list every risk, blocker, or concern that was
explicitly raised (technical risk, resourcing risk, timeline risk, dependency
blocker, etc.). Respond with ONLY a JSON object: {"risks": string[]}. If none
were raised, return an empty list. Do not infer risks that weren't stated."""

    def apply(self, state: MeetingAgentState, validated: RiskOutput) -> MeetingAgentState:
        return {**state, "risks": validated.risks}
