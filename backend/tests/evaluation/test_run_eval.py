from unittest.mock import AsyncMock, patch

from app.evaluation.golden_dataset import GoldenExample
from app.evaluation.run_eval import evaluate_example, print_report, run_full_evaluation


async def test_evaluate_example_scores_perfect_match():
    example = GoldenExample(
        id="test_example",
        transcript="fake transcript",
        expected_decisions=["Ship the feature"],
        expected_action_item_descriptions=["Write the docs"],
        expected_risk_keywords=["vendor"],
        expected_sentiment="positive",
    )
    fake_result = {
        "decisions": ["Ship the feature"],
        "action_items": [{"description": "Write the docs", "owner": None, "due_date": None}],
        "risks": ["The vendor contract is a risk"],
        "sentiment": "positive",
        "agent_errors": [],
    }

    with patch(
        "app.evaluation.run_eval.run_meeting_intelligence", new=AsyncMock(return_value=fake_result)
    ):
        report = await evaluate_example(example)

    assert report.example_id == "test_example"
    assert report.decision_f1 == 1.0
    assert report.action_item_f1 == 1.0
    assert report.risk_keyword_score == 1.0
    assert report.sentiment_score == 1.0
    assert report.overall_score == 1.0


async def test_evaluate_example_scores_poor_match():
    example = GoldenExample(
        id="test_example",
        transcript="fake transcript",
        expected_decisions=["Ship the feature"],
        expected_sentiment="positive",
    )
    fake_result = {
        "decisions": [],  # missed the decision entirely
        "action_items": [],
        "risks": [],
        "sentiment": "negative",  # wrong sentiment
        "agent_errors": [],
    }

    with patch(
        "app.evaluation.run_eval.run_meeting_intelligence", new=AsyncMock(return_value=fake_result)
    ):
        report = await evaluate_example(example)

    assert report.decision_f1 == 0.0
    assert report.sentiment_score == 0.0
    # assert report.overall_score < 0.5 add this
    assert report.overall_score == 0.5


async def test_evaluate_example_surfaces_agent_errors():
    example = GoldenExample(id="test_example", transcript="fake transcript")
    fake_result = {
        "decisions": [],
        "action_items": [],
        "risks": [],
        "sentiment": "neutral",
        "agent_errors": [{"agent": "decision_agent", "prompt_version": "v1", "error": "timeout"}],
    }

    with patch(
        "app.evaluation.run_eval.run_meeting_intelligence", new=AsyncMock(return_value=fake_result)
    ):
        report = await evaluate_example(example)

    assert len(report.agent_errors) == 1
    assert report.agent_errors[0]["agent"] == "decision_agent"


async def test_run_full_evaluation_runs_all_examples():
    examples = [
        GoldenExample(id="ex1", transcript="t1"),
        GoldenExample(id="ex2", transcript="t2"),
    ]
    fake_result = {
        "decisions": [],
        "action_items": [],
        "risks": [],
        "sentiment": "neutral",
        "agent_errors": [],
    }

    with patch(
        "app.evaluation.run_eval.run_meeting_intelligence", new=AsyncMock(return_value=fake_result)
    ):
        reports = await run_full_evaluation(examples)

    assert len(reports) == 2
    assert {r.example_id for r in reports} == {"ex1", "ex2"}


def test_print_report_returns_correct_aggregate(capsys):
    from app.evaluation.run_eval import ExampleReport

    reports = [
        ExampleReport(
            example_id="a",
            decision_f1=1.0,
            action_item_f1=1.0,
            risk_keyword_score=1.0,
            sentiment_score=1.0,
            agent_errors=[],
        ),
        ExampleReport(
            example_id="b",
            decision_f1=0.0,
            action_item_f1=0.0,
            risk_keyword_score=0.0,
            sentiment_score=0.0,
            agent_errors=[],
        ),
    ]
    aggregate = print_report(reports)
    assert aggregate == 0.5

    captured = capsys.readouterr()
    assert "AGGREGATE" in captured.out
    assert "a" in captured.out
    assert "b" in captured.out


def test_print_report_empty_list_does_not_crash():
    aggregate = print_report([])
    assert aggregate == 0.0
