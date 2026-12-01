from pydantic import BaseModel

from app.agents.base import BaseAgent
from app.agents.state import MeetingAgentState


class ActionItem(BaseModel):
    description: str
    owner: str | None = None
    due_date: str | None = None


class ActionItemOutput(BaseModel):
    action_items: list[ActionItem] = []
    deadlines: list[str] = []


class ActionItemAgent(BaseAgent):
    name = "action_item_agent"
    output_schema = ActionItemOutput
    system_prompt = """You are an action-item extraction specialist.
Given a meeting transcript, extract every task someone committed to doing.
For each, identify the description, the owner if stated (else null), and any
due date or timeframe if stated (else null). Also separately list any
explicit deadlines mentioned in the meeting (project deadlines, milestones),
even if not tied to a specific action item.
Respond with ONLY a JSON object:
{"action_items": [{"description": string, "owner": string|null, "due_date": string|null}],
 "deadlines": string[]}
Never invent an owner or date that wasn't stated."""

    def apply(self, state: MeetingAgentState, validated: ActionItemOutput) -> MeetingAgentState:
        return {
            **state,
            "action_items": [item.model_dump() for item in validated.action_items],
            "deadlines": validated.deadlines,
        }
