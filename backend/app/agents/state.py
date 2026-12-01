"""
Shared state passed between nodes in the meeting-intelligence LangGraph.

Each agent reads `transcript_text` and writes to its own dedicated key, so
agents never overwrite each other's output — the coordinator node is the
only place results get merged.
"""

from typing import Annotated, TypedDict


def _keep_last(existing: object, new: object) -> object:
    return new


class MeetingAgentState(TypedDict, total=False):
    # Annotated with a reducer like every other field below: the graph
    # fans out from START into five agent nodes that run concurrently in
    # the same super-step. Any state key without a reducer can only be
    # written by one node per step -- if more than one agent's .run()
    # includes transcript_text in its returned partial state (even just
    # echoing the same string back unchanged), LangGraph raises
    # InvalidUpdateError rather than silently reconciling the writes.
    transcript_text: Annotated[str, _keep_last]

    executive_summary: Annotated[str, _keep_last]
    decisions: Annotated[list[str], _keep_last]
    action_items: Annotated[list[dict], _keep_last]
    risks: Annotated[list[str], _keep_last]
    deadlines: Annotated[list[str], _keep_last]
    open_questions: Annotated[list[str], _keep_last]
    sentiment: Annotated[str, _keep_last]

    # Per-agent metadata for observability/evaluation
    agent_errors: Annotated[list[dict], _keep_last]

    # Reproducibility: which model + prompt version produced this run's
    # output, stamped in regardless of which agents succeeded or failed.
    provenance: Annotated[dict, _keep_last]