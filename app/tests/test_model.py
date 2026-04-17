from app.models.model import Entry, Refinement, normalize_transcript_text


def test_normalize_transcript_text_handles_none_empty_and_plain_text() -> None:
    assert normalize_transcript_text(None) is None
    assert normalize_transcript_text("   ") == ""
    assert normalize_transcript_text("  Hello  ") == "Hello"


def test_normalize_transcript_text_prefers_original_text_for_indiscernible() -> None:
    assert normalize_transcript_text("[indiscernible]", " Recovered ") == "Recovered"


def test_normalize_transcript_text_returns_canonical_marker_when_needed() -> None:
    assert normalize_transcript_text("indiscernible") == "[indiscernible]"
    assert normalize_transcript_text("[indiscernible]", " indiscernible ") == "[indiscernible]"


def test_entry_validator_uses_normalized_original_text() -> None:
    entry = Entry.model_validate(
        {
            "t": "[indiscernible]",
            "s": 1.0,
            "e": 2.0,
            "p": "p1",
            "S": "A",
            "ot": " Recovered text ",
        }
    )

    assert entry.t == "Recovered text"
    assert entry.ot == "Recovered text"


def test_refinement_validator_normalizes_text() -> None:
    refinement = Refinement.model_validate(
        {
            "s": 1.0,
            "e": 2.0,
            "i": "word-insert",
            "rt": " indiscernible ",
        }
    )

    assert refinement.rt == "[indiscernible]"
