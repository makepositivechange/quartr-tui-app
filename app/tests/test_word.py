from unittest.mock import patch

from app.respository.word import Paragraph, Word


def test_word_mark_refined_and_render_escape_text() -> None:
    word = Word(1.0, 2.0, "[tag]", "A", "p1")

    with patch("app.respository.word.monotonic", return_value=10.0):
        word.mark_refined("bold red")

    assert word.highlight_until == 12.5
    assert word.has_active_highlight(11.0) is True
    assert word.render(11.0) == r"[bold red]\[tag][/]"
    assert word.render(20.0) == r"\[tag]"


def test_word_render_returns_empty_for_blank_text() -> None:
    word = Word(1.0, 2.0, "   ", "A", "p1")

    assert word.render(0.0) == ""


def test_paragraph_render_attaches_punctuation_and_tracks_speaker() -> None:
    paragraph = Paragraph("p1")
    paragraph.add(Word(1.0, 1.1, "Hello", "A", "p1"))
    paragraph.add(Word(1.1, 1.2, ",", "A", "p1"))
    paragraph.add(Word(1.3, 1.4, "world", "B", "p1"))
    paragraph.add(Word(1.4, 1.5, "!", "A", "p1"))

    assert paragraph.render(0.0) == "Hello, world!"
    assert paragraph.speaker() == "A"


def test_paragraph_add_replaces_existing_word_and_remove_filters_by_start_time() -> None:
    paragraph = Paragraph("p1")
    paragraph.add(Word(1.0, 1.1, "old", "A", "p1"))
    paragraph.add(Word(1.0, 1.1, "new", "A", "p1"))
    paragraph.remove(3.0)

    assert [word.text for word in paragraph.words] == ["new"]

    paragraph.remove(1.0)

    assert paragraph.words == []


def test_paragraph_speaker_defaults_to_unknown() -> None:
    paragraph = Paragraph("p1")
    paragraph.add(Word(1.0, 1.1, "hello", None, "p1"))

    assert paragraph.speaker() == "Unknown Speaker"
