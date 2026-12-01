"""
Scoring for the meeting-intelligence eval harness.

Deliberately uses fuzzy/substring matching rather than exact string
equality: an agent extracting "Team will roll out Q3 launch in phases"
against a golden label of "Phased rollout for Q3 launch" is CORRECT even
though the strings differ -- meeting-intelligence extraction is inherently
paraphrastic. `difflib.SequenceMatcher` similarity + keyword containment is
a deliberately simple, dependency-free approximation of "close enough."

Known limitation, stated plainly: this can both under- and over-credit --
a superficially similar but semantically wrong extraction could score well,
and a correct-but-very-differently-phrased one could score poorly. For
higher-stakes evaluation, an LLM-as-judge pass would catch semantic
mismatches this can't; that's flagged as a follow-up in docs/evaluation.md
rather than being pretended-away here.
"""

from dataclasses import dataclass, field
from difflib import SequenceMatcher

SIMILARITY_THRESHOLD = 0.45  # empirically chosen: catches paraphrase, not just typos


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()


def _best_match_score(candidate: str, pool: list[str]) -> float:
    if not pool:
        return 0.0
    return max(_similarity(candidate, item) for item in pool)


@dataclass
class MatchScore:
    """Recall = of the expected items, how many did the agent find?
    Precision = of the items the agent produced, how many were expected?
    Both matter: recall alone lets an agent pass by over-generating."""

    recall: float
    precision: float
    matched_expected: list[str] = field(default_factory=list)
    unmatched_expected: list[str] = field(default_factory=list)
    unmatched_actual: list[str] = field(default_factory=list)

    @property
    def f1(self) -> float:
        if self.precision + self.recall == 0:
            return 0.0
        return 2 * self.precision * self.recall / (self.precision + self.recall)


def score_list_extraction(expected: list[str], actual: list[str]) -> MatchScore:
    """Fuzzy-matches two lists of free-text strings (decisions, action item
    descriptions, etc.) against each other."""
    if not expected and not actual:
        # Both correctly empty -- perfect score, not a divide-by-zero edge case.
        return MatchScore(recall=1.0, precision=1.0)
    if not expected:
        # Agent produced items where none were expected -- pure precision failure.
        return MatchScore(recall=1.0, precision=0.0, unmatched_actual=list(actual))
    if not actual:
        return MatchScore(recall=0.0, precision=1.0, unmatched_expected=list(expected))

    matched_expected = []
    unmatched_expected = []
    for exp in expected:
        if _best_match_score(exp, actual) >= SIMILARITY_THRESHOLD:
            matched_expected.append(exp)
        else:
            unmatched_expected.append(exp)

    matched_actual_count = 0
    unmatched_actual = []
    for act in actual:
        if _best_match_score(act, expected) >= SIMILARITY_THRESHOLD:
            matched_actual_count += 1
        else:
            unmatched_actual.append(act)

    recall = len(matched_expected) / len(expected)
    precision = matched_actual_count / len(actual)

    return MatchScore(
        recall=recall,
        precision=precision,
        matched_expected=matched_expected,
        unmatched_expected=unmatched_expected,
        unmatched_actual=unmatched_actual,
    )


def score_keyword_presence(expected_keywords: list[str], actual_texts: list[str]) -> float:
    """For risks/deadlines where we care 'was this topic mentioned at all'
    more than exact phrasing -- e.g. did ANY extracted risk mention 'vendor'?"""
    if not expected_keywords:
        return 1.0
    combined_text = " ".join(actual_texts).lower()
    hits = sum(1 for kw in expected_keywords if kw.lower() in combined_text)
    return hits / len(expected_keywords)


def score_sentiment(expected: str | None, actual: str | None) -> float:
    if expected is None:
        return 1.0
    return 1.0 if expected == actual else 0.0
