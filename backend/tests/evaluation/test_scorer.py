from app.evaluation.scorer import score_keyword_presence, score_list_extraction, score_sentiment


def test_perfect_match_scores_full_recall_and_precision():
    result = score_list_extraction(["Ship the feature"], ["Ship the feature"])
    assert result.recall == 1.0
    assert result.precision == 1.0
    assert result.f1 == 1.0


def test_paraphrased_match_still_scores_well():
    result = score_list_extraction(
        ["Phased rollout for Q3 launch"],
        ["Team decided on a phased rollout approach for the Q3 launch"],
    )
    assert result.recall == 1.0
    assert result.precision == 1.0


def test_completely_different_text_scores_zero():
    result = score_list_extraction(
        ["Ship the feature"], ["Completely unrelated statement about lunch"]
    )
    assert result.recall == 0.0
    assert result.precision == 0.0


def test_both_empty_is_perfect_score():
    result = score_list_extraction([], [])
    assert result.recall == 1.0
    assert result.precision == 1.0
    assert result.f1 == 1.0


def test_hallucinated_items_penalize_precision_only():
    """Nothing was expected, but the agent produced items anyway -- recall
    is vacuously perfect (nothing to miss), precision must be zero."""
    result = score_list_extraction([], ["Invented decision that was never made"])
    assert result.recall == 1.0
    assert result.precision == 0.0


def test_missed_items_penalize_recall_only():
    result = score_list_extraction(["Important decision"], [])
    assert result.recall == 0.0
    assert result.precision == 1.0


def test_partial_overlap_scores_proportionally():
    expected = ["Ship the payment feature", "Migrate the database", "Rewrite onboarding flow"]
    actual = ["Ship the payment feature", "Completely unrelated statement about lunch"]
    result = score_list_extraction(expected, actual)
    # Only "Ship the payment feature" matches -> 1/3 recall, 1/2 precision
    assert abs(result.recall - (1 / 3)) < 0.01
    assert abs(result.precision - 0.5) < 0.01


def test_f1_is_harmonic_mean():
    result = score_list_extraction(
        ["Ship the payment feature", "Migrate the database"], ["Ship the payment feature"]
    )
    # recall=0.5, precision=1.0 -> f1 = 2*0.5*1/(0.5+1) = 0.667
    assert abs(result.f1 - 0.6667) < 0.01


def test_keyword_presence_all_found():
    score = score_keyword_presence(["vendor", "payment"], ["The vendor payment system is at risk"])
    assert score == 1.0


def test_keyword_presence_partial():
    score = score_keyword_presence(["vendor", "payment"], ["The vendor system is fine"])
    assert score == 0.5


def test_keyword_presence_none_expected_is_perfect():
    score = score_keyword_presence([], ["anything at all"])
    assert score == 1.0


def test_keyword_presence_case_insensitive():
    score = score_keyword_presence(["VENDOR"], ["there was a vendor issue"])
    assert score == 1.0


def test_sentiment_match():
    assert score_sentiment("positive", "positive") == 1.0
    assert score_sentiment("positive", "negative") == 0.0


def test_sentiment_no_expectation_is_perfect():
    assert score_sentiment(None, "anything") == 1.0
