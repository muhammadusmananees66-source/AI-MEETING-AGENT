"""
Evaluation harness: runs the real `run_meeting_intelligence` agent graph
against every example in the golden dataset and scores the output.

Usage (needs a real OPENAI_API_KEY -- this makes real, billed LLM calls):
    python -m app.evaluation.run_eval

Exits non-zero if the aggregate F1 falls below `QUALITY_GATE_THRESHOLD`,
so this is wireable as a CI quality gate on a schedule (e.g. nightly)
without blocking every PR on LLM API cost/latency -- see the
`eval-harness-smoke` CI job for the PR-time version, which validates the
harness logic itself using a fake LLM client instead of spending real
API budget on every push.
"""

import asyncio
import sys
from dataclasses import dataclass

from app.agents.graph import run_meeting_intelligence
from app.evaluation.golden_dataset import GOLDEN_DATASET, GoldenExample
from app.evaluation.scorer import score_keyword_presence, score_list_extraction, score_sentiment

QUALITY_GATE_THRESHOLD = 0.7  # aggregate mean F1/score across all examples


@dataclass
class ExampleReport:
    example_id: str
    decision_f1: float
    action_item_f1: float
    risk_keyword_score: float
    sentiment_score: float
    agent_errors: list[dict]

    @property
    def overall_score(self) -> float:
        scores = [
            self.decision_f1,
            self.action_item_f1,
            self.risk_keyword_score,
            self.sentiment_score,
        ]
        return sum(scores) / len(scores)


async def evaluate_example(example: GoldenExample) -> ExampleReport:
    result = await run_meeting_intelligence(example.transcript)

    decision_score = score_list_extraction(example.expected_decisions, result.get("decisions", []))
    action_item_score = score_list_extraction(
        example.expected_action_item_descriptions,
        [item.get("description", "") for item in result.get("action_items", [])],
    )
    risk_score = score_keyword_presence(example.expected_risk_keywords, result.get("risks", []))
    sentiment_score = score_sentiment(example.expected_sentiment, result.get("sentiment"))

    return ExampleReport(
        example_id=example.id,
        decision_f1=decision_score.f1,
        action_item_f1=action_item_score.f1,
        risk_keyword_score=risk_score,
        sentiment_score=sentiment_score,
        agent_errors=result.get("agent_errors", []),
    )


async def run_full_evaluation(dataset: list[GoldenExample] | None = None) -> list[ExampleReport]:
    examples = dataset if dataset is not None else GOLDEN_DATASET
    return [await evaluate_example(example) for example in examples]


def print_report(reports: list[ExampleReport]) -> float:
    print(
        f"{'Example':<35} {'Decisions':>10} {'ActionItems':>12} {'Risks':>8} {'Sentiment':>10} {'Overall':>8}"
    )
    print("-" * 90)
    for r in reports:
        print(
            f"{r.example_id:<35} {r.decision_f1:>10.2f} {r.action_item_f1:>12.2f} "
            f"{r.risk_keyword_score:>8.2f} {r.sentiment_score:>10.2f} {r.overall_score:>8.2f}"
        )
        if r.agent_errors:
            print(f"  agent_errors: {r.agent_errors}")

    aggregate = sum(r.overall_score for r in reports) / len(reports) if reports else 0.0
    print("-" * 90)
    print(f"{'AGGREGATE':<35} {'':>10} {'':>12} {'':>8} {'':>10} {aggregate:>8.2f}")
    print(f"Quality gate threshold: {QUALITY_GATE_THRESHOLD}")
    return aggregate


def main() -> int:
    reports = asyncio.run(run_full_evaluation())
    aggregate = print_report(reports)

    if aggregate < QUALITY_GATE_THRESHOLD:
        print(
            f"\nFAILED: aggregate score {aggregate:.2f} is below threshold {QUALITY_GATE_THRESHOLD}"
        )
        return 1

    print(f"\nPASSED: aggregate score {aggregate:.2f} meets threshold {QUALITY_GATE_THRESHOLD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
