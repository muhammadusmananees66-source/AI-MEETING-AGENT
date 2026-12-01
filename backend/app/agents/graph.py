# 1. supports actual render and 2 supports demo render 




# """
# Coordinator: wires the individual agents into a LangGraph StateGraph.

# Topology: a single fan-out from START into five independent agent nodes
# (summarization, decision, action-item, risk, quality), each writing to its
# own state key, then a fan-in into an `assemble` node that builds the final
# `MeetingIntelligence` result. Agents run concurrently since they don't
# depend on each other's output — only on the shared transcript.
# """

# from datetime import UTC, datetime

# from langgraph.graph import END, START, StateGraph
# from openai import AsyncOpenAI

# from app.agents.action_item_agent import ActionItemAgent
# from app.agents.decision_agent import DecisionAgent
# from app.agents.quality_agent import QualityAgent
# from app.agents.risk_agent import RiskAgent
# from app.agents.state import MeetingAgentState
# from app.agents.summarization_agent import SummarizationAgent
# from app.core.config import get_settings

# settings = get_settings()

# ALL_AGENT_CLASSES = [
#     SummarizationAgent,
#     DecisionAgent,
#     ActionItemAgent,
#     RiskAgent,
#     QualityAgent,
# ]


# def build_provenance() -> dict:
#     """Reproducibility manifest for a single agent-graph run: exactly which
#     model and which version of each agent's prompt produced this output.

#     Without this, "why did this meeting's summary get worse" is
#     undebuggable after the fact -- you'd have no record of whether the
#     model changed, a prompt changed, or the transcript itself was just
#     unusual. Stamped into every run's state regardless of whether agents
#     succeed or fail, so even a partially-failed run has a record of what
#     was attempted."""
#     return {
#         "openai_model": settings.OPENAI_MODEL,
#         "transcription_provider": settings.TRANSCRIPTION_PROVIDER,
#         "agent_prompt_versions": {cls.name: cls.PROMPT_VERSION for cls in ALL_AGENT_CLASSES},
#         "generated_at": datetime.now(UTC).isoformat(),
#     }


# def build_meeting_graph(client: AsyncOpenAI | None = None):
#     client = client or AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

#     summarization_agent = SummarizationAgent(client)
#     decision_agent = DecisionAgent(client)
#     action_item_agent = ActionItemAgent(client)
#     risk_agent = RiskAgent(client)
#     quality_agent = QualityAgent(client)

#     graph = StateGraph(MeetingAgentState)

#     graph.add_node(summarization_agent.name, summarization_agent.run)
#     graph.add_node(decision_agent.name, decision_agent.run)
#     graph.add_node(action_item_agent.name, action_item_agent.run)
#     graph.add_node(risk_agent.name, risk_agent.run)
#     graph.add_node(quality_agent.name, quality_agent.run)

#     for node_name in (
#         summarization_agent.name,
#         decision_agent.name,
#         action_item_agent.name,
#         risk_agent.name,
#         quality_agent.name,
#     ):
#         graph.add_edge(START, node_name)
#         graph.add_edge(node_name, END)

#     return graph.compile()


# async def run_meeting_intelligence(transcript_text: str) -> MeetingAgentState:
#     """Runs all agents against a transcript and returns the merged state."""
#     app_graph = build_meeting_graph()
#     initial_state: MeetingAgentState = {
#         "transcript_text": transcript_text,
#         "agent_errors": [],
#         "provenance": build_provenance(),
#     }
#     result = await app_graph.ainvoke(initial_state)
#     return result






"""
Coordinator: wires the individual agents into a LangGraph StateGraph.

Topology: a single fan-out from START into five independent agent nodes
(summarization, decision, action-item, risk, quality), each writing to its
own state key, then a fan-in into an `assemble` node that builds the final
`MeetingIntelligence` result. Agents run concurrently since they don't
depend on each other's output — only on the shared transcript.
"""

from datetime import UTC, datetime

from langgraph.graph import END, START, StateGraph
from openai import AsyncOpenAI

from app.agents.action_item_agent import ActionItemAgent
from app.agents.decision_agent import DecisionAgent
from app.agents.quality_agent import QualityAgent
from app.agents.risk_agent import RiskAgent
from app.agents.state import MeetingAgentState
from app.agents.summarization_agent import SummarizationAgent
from app.core.config import get_settings

settings = get_settings()

ALL_AGENT_CLASSES = [
    SummarizationAgent,
    DecisionAgent,
    ActionItemAgent,
    RiskAgent,
    QualityAgent,
]


def build_provenance() -> dict:
    """Reproducibility manifest for a single agent-graph run: exactly which
    model and which version of each agent's prompt produced this output.

    Without this, "why did this meeting's summary get worse" is
    undebuggable after the fact -- you'd have no record of whether the
    model changed, a prompt changed, or the transcript itself was just
    unusual. Stamped into every run's state regardless of whether agents
    succeed or fail, so even a partially-failed run has a record of what
    was attempted."""
    return {
        "llm_provider": settings.LLM_PROVIDER,
        "llm_model": settings.LLM_MODEL,
        "transcription_provider": settings.TRANSCRIPTION_PROVIDER,
        "agent_prompt_versions": {cls.name: cls.PROMPT_VERSION for cls in ALL_AGENT_CLASSES},
        "generated_at": datetime.now(UTC).isoformat(),
    }


def _build_llm_client() -> AsyncOpenAI:
    """Returns an AsyncOpenAI client pointed at whichever provider is
    configured. Groq implements the OpenAI chat-completions API, so this
    is the only place that needs to know which provider is active -- every
    agent just calls client.chat.completions.create(...) unaware of which
    backend is actually serving the request."""
    if settings.LLM_PROVIDER == "groq":
        return AsyncOpenAI(api_key=settings.GROQ_API_KEY, base_url=settings.GROQ_BASE_URL)
    return AsyncOpenAI(api_key=settings.OPENAI_API_KEY)


def build_meeting_graph(client: AsyncOpenAI | None = None):
    client = client or _build_llm_client()

    summarization_agent = SummarizationAgent(client)
    decision_agent = DecisionAgent(client)
    action_item_agent = ActionItemAgent(client)
    risk_agent = RiskAgent(client)
    quality_agent = QualityAgent(client)

    graph = StateGraph(MeetingAgentState)

    graph.add_node(summarization_agent.name, summarization_agent.run)
    graph.add_node(decision_agent.name, decision_agent.run)
    graph.add_node(action_item_agent.name, action_item_agent.run)
    graph.add_node(risk_agent.name, risk_agent.run)
    graph.add_node(quality_agent.name, quality_agent.run)

    for node_name in (
        summarization_agent.name,
        decision_agent.name,
        action_item_agent.name,
        risk_agent.name,
        quality_agent.name,
    ):
        graph.add_edge(START, node_name)
        graph.add_edge(node_name, END)

    return graph.compile()


async def run_meeting_intelligence(transcript_text: str) -> MeetingAgentState:
    """Runs all agents against a transcript and returns the merged state."""
    app_graph = build_meeting_graph()
    initial_state: MeetingAgentState = {
        "transcript_text": transcript_text,
        "agent_errors": [],
        "provenance": build_provenance(),
    }
    result = await app_graph.ainvoke(initial_state)
    return result
