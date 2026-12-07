from app.evaluation.golden_dataset import GOLDEN_DATASET


def test_dataset_is_not_empty():
    assert len(GOLDEN_DATASET) > 0


def test_all_examples_have_unique_ids():
    ids = [ex.id for ex in GOLDEN_DATASET]
    assert len(ids) == len(set(ids)), "Golden dataset has duplicate example IDs"


def test_all_examples_have_nonempty_transcripts():
    for ex in GOLDEN_DATASET:
        assert ex.transcript.strip(), f"Example '{ex.id}' has an empty transcript"


def test_all_examples_have_at_least_one_expectation():
    """An example asserting nothing isn't testing anything -- catch golden
    examples that were added but never actually labeled."""
    for ex in GOLDEN_DATASET:
        has_expectation = (
            ex.expected_decisions
            or ex.expected_action_item_descriptions
            or ex.expected_risk_keywords
            or ex.expected_sentiment is not None
        )
        assert has_expectation, f"Example '{ex.id}' has no expected outputs at all"


def test_includes_a_negative_case():
    """At least one example must expect EMPTY decisions/action-items --
    otherwise the dataset never tests for hallucination (agents inventing
    items that weren't in the transcript)."""
    has_negative_case = any(
        ex.expected_decisions == [] and ex.expected_action_item_descriptions == []
        for ex in GOLDEN_DATASET
    )
    assert has_negative_case, "Golden dataset should include at least one no-hallucination case"
