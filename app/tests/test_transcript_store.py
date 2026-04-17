from unittest.mock import patch

from app.models.model import Entry
from app.respository.transcript import TranscriptStore


def make_entry(
    text: str,
    start: float,
    end: float,
    paragraph: str,
    speaker: str | None = "A",
) -> Entry:
    return Entry.model_validate(
        {
            "t": text,
            "s": start,
            "e": end,
            "p": paragraph,
            "S": speaker,
        }
    )


def test_add_entry_replaces_existing_word_and_render_formats_paragraphs() -> None:
    store = TranscriptStore()
    store.add_entry(make_entry("Hello", 1.0, 1.5, "p1", "A"))
    store.add_entry(make_entry(",", 1.5, 1.6, "p1", "A"))
    store.add_entry(make_entry("there", 2.0, 2.5, "p1", "A"))
    store.add_entry(make_entry("updated", 2.0, 2.5, "p1", "A"))

    lines = store.render()

    assert store.words[2.0].text == "updated"
    assert lines == ["[bold cyan]Speaker A:[/]", "Hello, updated", ""]


def test_word_update_marks_refined_and_ignores_missing_or_same_values() -> None:
    store = TranscriptStore()
    store.add_entry(make_entry("hello", 1.0, 1.5, "p1"))

    with patch("app.respository.word.monotonic", return_value=20.0):
        store.word_update(1.0, "changed")

    assert store.words[1.0].text == "changed"
    assert store.words[1.0].highlight_style == "bold black on yellow"
    assert store.words[1.0].highlight_until == 22.5

    store.word_update(1.0, "changed")
    store.word_update(9.0, "missing")

    assert store.words[1.0].text == "changed"


def test_word_delete_removes_words_from_store_and_paragraph() -> None:
    store = TranscriptStore()
    store.add_entry(make_entry("hello", 1.0, 1.5, "p1"))

    store.word_delete(1.0)

    assert store.words == {}
    assert store.paragraphs["p1"].words == []


def test_word_insert_reuses_nearest_paragraph_and_speaker() -> None:
    store = TranscriptStore()
    store.add_entry(make_entry("hello", 1.0, 1.5, "p1", "A"))
    store.add_entry(make_entry("world", 2.0, 2.5, "p1", "A"))

    with patch("app.respository.word.monotonic", return_value=30.0):
        store.word_insert(1.6, 1.8, "new")

    inserted = store.words[1.6]
    assert inserted.p_id == "p1"
    assert inserted.speaker == "A"
    assert inserted.text == "new"
    assert inserted.highlight_style == "bold black on green"
    assert inserted.highlight_until == 32.5


def test_word_insert_uses_dynamic_defaults_when_store_is_empty() -> None:
    store = TranscriptStore()

    store.word_insert(3.0, 3.5, "fresh")

    inserted = store.words[3.0]
    assert inserted.p_id == "dynamic"
    assert inserted.speaker is None
    assert "dynamic" in store.paragraphs


def test_paragraph_split_creates_new_paragraph_for_following_words() -> None:
    store = TranscriptStore()
    store.add_entry(make_entry("first", 1.0, 1.5, "p1"))
    store.add_entry(make_entry("second", 2.0, 2.5, "p1"))

    store.paragraph_split(1.8)

    assert "p1_split" in store.paragraphs
    assert [word.text for word in store.paragraphs["p1"].words] == ["first"]
    assert [word.text for word in store.paragraphs["p1_split"].words] == ["second"]
    assert store.words[2.0].p_id == "p1_split"


def test_has_active_highlights_and_internal_lookup_helpers() -> None:
    store = TranscriptStore()
    store.add_entry(make_entry("alpha", 1.0, 1.5, "p1", "A"))
    store.add_entry(make_entry("beta", 5.0, 5.5, "p2", "B"))
    store.words[1.0].highlight_style = "style"
    store.words[1.0].highlight_until = 100.0

    with patch("app.respository.transcript.monotonic", return_value=10.0):
        assert store.has_active_highlights() is True

    assert store._find_paragraph_for_time(5.2) == "p2"
    assert store._find_paragraph_for_time(3.0) == "p1"
    assert store._find_speaker_for_time(4.8, "missing") == "B"


def test_internal_helpers_return_empty_defaults_without_words() -> None:
    store = TranscriptStore()

    assert store._find_paragraph_for_time(1.0) == "dynamic"
    assert store._find_speaker_for_time(1.0, "dynamic") is None
