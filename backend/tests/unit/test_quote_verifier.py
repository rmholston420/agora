"""§13.1 quote verification — pure-layer unit tests.

Focus: v2 footnote-artifact stripping. Fetched HTML glues citation
artifacts to words ("Paris[b] is the capital…"); a model quoting the
sentence cleanly must still verify (the 2026-12-21 acceptance run h
hit exactly this: qualifying_support stayed 0 on a supported claim).
"""

from agora.services.quote_verifier import (
    QUOTE_COMPARISON_VERSION,
    quote_comparison_normalize,
    verify_quote,
)


def test_version_is_two() -> None:
    assert QUOTE_COMPARISON_VERSION == 2


def test_footnote_artifact_clean_quote_verifies() -> None:
    passage = (
        "Paris[b] is the capital and largest city of France, "
        "with an estimated city population of 2.04 million."
    )
    v = verify_quote("Paris is the capital and largest city of France", passage)
    assert v.mode == "normalized_match"
    assert v.verified
    assert v.version == 2


def test_footnote_artifact_quote_with_marker_verifies() -> None:
    passage = "Paris[b] is the capital and largest city of France."
    v = verify_quote("Paris[b] is the capital and largest city of France.", passage)
    assert v.verified


def test_numeric_footnote_artifact() -> None:
    passage = "The river[1] flows north through the city."
    v = verify_quote("The river flows north through the city.", passage)
    assert v.mode == "normalized_match"
    assert v.verified


def test_spaced_bracket_not_stripped() -> None:
    # A bracketed token preceded by whitespace is content, not an artifact.
    passage = "The [bracketed] term appears here."
    assert quote_comparison_normalize(passage) == "the [bracketed] term appears here."
    v = verify_quote("The bracketed term appears here.", passage)
    assert v.mode == "not_found"


def test_exact_match_still_preferred() -> None:
    v = verify_quote("exact words here", "prefix exact words here suffix")
    assert v.mode == "exact_match"
    assert v.offsets == (7, 23)


def test_whitespace_and_case_folding_unchanged() -> None:
    v = verify_quote("Paris  is\nthe CAPITAL", "paris is the capital of france")
    assert v.mode == "normalized_match"
    assert v.verified


def test_absent_quote_is_not_found() -> None:
    v = verify_quote("Berlin is the capital", "Paris is the capital and largest city of France.")
    assert v.mode == "not_found"
    assert not v.verified


def test_unknown_version_raises() -> None:
    import pytest

    with pytest.raises(ValueError, match="unknown quote comparison version"):
        verify_quote("absent quote", "passage text", version=1)
