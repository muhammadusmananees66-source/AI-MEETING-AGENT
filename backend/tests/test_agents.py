import json
from types import SimpleNamespace

import pytest

from app.agents.action_item_agent import ActionItemAgent
from app.agents.decision_agent import DecisionAgent
from app.agents.quality_agent import QualityAgent
from app.agents.risk_agent import RiskAgent
from app.agents.summarization_agent import SummarizationAgent


class FakeOpenAIClient:
    """Stands in for AsyncOpenAI; returns a canned JSON payload."""

    def __init__(self, payload: dict | None = None, raise_error: bool = False):
        self._payload = payload or {}
        self._raise_error = raise_error
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        if self._raise_error:
            raise RuntimeError("simulated API failure")
        content = json.dumps(self._payload)
        message = SimpleNamespace(content=content)
        choice = SimpleNamespace(message=message)
        return SimpleNamespace(choices=[choice])


async def test_summarization_agent_writes_summary():
    fake_client = FakeOpenAIClient({"executive_summary": "The team agreed on the Q3 roadmap."})
    agent = SummarizationAgent(fake_client)

    result = await agent.run({"transcript_text": "some transcript"})

    assert result["executive_summary"] == "The team agreed on the Q3 roadmap."


async def test_decision_agent_writes_decisions():
    fake_client = FakeOpenAIClient({"decisions": ["Ship feature X by Friday"]})
    agent = DecisionAgent(fake_client)

    result = await agent.run({"transcript_text": "some transcript"})

    assert result["decisions"] == ["Ship feature X by Friday"]


async def test_action_item_agent_writes_items_and_deadlines():
    fake_client = FakeOpenAIClient(
        {
            "action_items": [{"description": "Write docs", "owner": "Sam", "due_date": "Monday"}],
            "deadlines": ["Launch on the 15th"],
        }
    )
    agent = ActionItemAgent(fake_client)

    result = await agent.run({"transcript_text": "some transcript"})

    assert result["action_items"] == [
        {"description": "Write docs", "owner": "Sam", "due_date": "Monday"}
    ]
    assert result["deadlines"] == ["Launch on the 15th"]


async def test_risk_agent_writes_risks():
    fake_client = FakeOpenAIClient({"risks": ["Vendor contract not yet signed"]})
    agent = RiskAgent(fake_client)

    result = await agent.run({"transcript_text": "some transcript"})

    assert result["risks"] == ["Vendor contract not yet signed"]


async def test_quality_agent_writes_questions_and_sentiment():
    fake_client = FakeOpenAIClient(
        {"open_questions": ["Who owns the migration?"], "sentiment": "mixed"}
    )
    agent = QualityAgent(fake_client)

    result = await agent.run({"transcript_text": "some transcript"})

    assert result["open_questions"] == ["Who owns the migration?"]
    assert result["sentiment"] == "mixed"


async def test_agent_records_error_instead_of_raising():
    fake_client = FakeOpenAIClient(raise_error=True)
    agent = DecisionAgent(fake_client)

    result = await agent.run({"transcript_text": "some transcript", "agent_errors": []})

    assert result["agent_errors"][0]["agent"] == "decision_agent"
    assert "decisions" not in result


async def test_agent_records_error_on_schema_validation_failure():
    # sentiment is not one of the allowed literal values -> validation error
    fake_client = FakeOpenAIClient({"sentiment": "ecstatic", "open_questions": []})
    agent = QualityAgent(fake_client)

    result = await agent.run({"transcript_text": "some transcript", "agent_errors": []})

    assert len(result["agent_errors"]) == 1
    assert result["agent_errors"][0]["agent"] == "quality_agent"
