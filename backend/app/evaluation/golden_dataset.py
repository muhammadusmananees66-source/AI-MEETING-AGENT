"""
Golden dataset for evaluating the meeting-intelligence agent pipeline.

Each example is a short, hand-written synthetic transcript paired with the
outputs a correct extraction should produce. This is deliberately small
(handful of examples, not hundreds) -- a golden set's value comes from being
carefully labeled and reviewed, not from volume. Growing this file is the
main way to make the eval harness more trustworthy over time; each new
example should represent a real failure mode observed in production
(a transcript the agents got wrong), not a synthetic variation for its own
sake.

Scoring is intentionally NOT full-transcript string matching -- meeting
transcripts are conversational and an agent's phrasing will legitimately
differ from the golden label's phrasing while still being correct. See
`scorer.py` for the fuzzy-matching approach and its limitations.
"""

from dataclasses import dataclass, field


@dataclass
class GoldenExample:
    id: str
    transcript: str
    expected_decisions: list[str] = field(default_factory=list)
    expected_action_item_descriptions: list[str] = field(default_factory=list)
    expected_risk_keywords: list[str] = field(default_factory=list)
    expected_sentiment: str | None = None
    notes: str = ""


GOLDEN_DATASET: list[GoldenExample] = [
    GoldenExample(
        id="clear_decision_and_action_item",
        transcript="""
        Alice: Okay, so for the Q3 launch -- I think we should go with the
        phased rollout instead of a big-bang release. Less risk.
        Bob: Agreed, phased rollout makes sense given the API rate limits
        we saw last time.
        Alice: Great, that's decided then -- phased rollout for Q3.
        Bob: I'll write up the rollout plan and have it ready by Thursday.
        Alice: Perfect, thanks Bob.
        """,
        expected_decisions=["Phased rollout for Q3 launch"],
        expected_action_item_descriptions=["Write up the rollout plan"],
        expected_sentiment="positive",
        notes="Simple case: one clear decision, one clear action item with owner+deadline.",
    ),
    GoldenExample(
        id="risk_and_blocker",
        transcript="""
        Carlos: I want to flag something -- the vendor API we depend on for
        payments has been rate-limiting us more aggressively this month.
        If that continues, it could block the checkout redesign.
        Dana: That's concerning. Do we have a fallback?
        Carlos: Not yet, that's the risk. We should look into it before
        committing to the redesign timeline.
        """,
        expected_risk_keywords=["vendor", "rate-limit", "payment"],
        expected_sentiment="negative",
        notes="Risk-heavy transcript with no decisions -- tests that the Decision Agent correctly returns an empty list rather than inventing one.",
    ),
    GoldenExample(
        id="no_action_items_pure_discussion",
        transcript="""
        Eve: So how did everyone find the new office layout?
        Frank: Honestly pretty good, I like being closer to the kitchen.
        Eve: Same. No complaints from my side either.
        Frank: Cool, glad it's working out.
        """,
        expected_decisions=[],
        expected_action_item_descriptions=[],
        expected_sentiment="positive",
        notes="Tests that agents don't hallucinate action items/decisions when there genuinely aren't any.",
    ),
    GoldenExample(
        id="multiple_owners_and_deadlines",
        transcript="""
        Grace: Let's divide up the audit prep. Henry, can you pull the
        access logs by end of day Wednesday?
        Henry: Sure, I'll have those ready.
        Grace: And Ivy, can you draft the compliance summary by Friday?
        Ivy: Yep, Friday works for me.
        Grace: Great, and I'll coordinate with legal on the timeline.
        """,
        expected_action_item_descriptions=[
            "Pull the access logs",
            "Draft the compliance summary",
            "Coordinate with legal on the timeline",
        ],
        expected_sentiment="neutral",
        notes="Tests multiple action items with distinct owners and deadlines in one transcript.",
    ),
]
