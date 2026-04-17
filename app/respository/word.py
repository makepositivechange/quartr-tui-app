"""
In-memory models for words and paragraphs.
"""
from collections import Counter
from string import punctuation
from time import monotonic
from typing import final

from rich.markup import escape

REFINEMENT_HIGHLIGHT_SECONDS = 2.5


@final
class Word:
    def __init__(
        self,
        s: float,
        e: float,
        text: str,
        speaker: str | None,
        p_id: str,
    ) -> None:
        self.s = s
        self.e = e
        self.text = text
        self.speaker = speaker
        self.p_id = p_id
        self.highlight_style: str | None = None
        self.highlight_until = 0.0

    def mark_refined(self, style: str) -> None:
        self.highlight_style = style
        self.highlight_until = monotonic() + REFINEMENT_HIGHLIGHT_SECONDS

    def has_active_highlight(self, now: float | None = None) -> bool:
        current_time = monotonic() if now is None else now
        return self.highlight_style is not None and current_time < self.highlight_until

    def render(self, now: float) -> str:
        text = self.text.strip()
        if not text:
            return ""

        escaped = escape(text)
        if not self.has_active_highlight(now):
            return escaped

        return f"[{self.highlight_style}]{escaped}[/]"

@final
class Paragraph:
    def __init__(self, p_id: str) -> None:
        self.id = p_id
        self.words: list[Word] = []

    def add(self, word: Word) -> None:
        self.remove(word.s)
        self.words.append(word)

    def remove(self, s: float) -> None:
        self.words = [w for w in self.words if w.s != s]

    def render(self, now: float) -> str:
        parts: list[str] = []

        for word in sorted(self.words, key=lambda item: item.s):
            text = word.render(now)
            if not text:
                continue

            if not parts or self._attaches_to_previous(text):
                if parts:
                    parts[-1] = f"{parts[-1]}{text}"
                else:
                    parts.append(text)
                continue

            parts.append(text)

        return " ".join(parts)

    def speaker(self) -> str:
        speakers = [w.speaker for w in self.words if w.speaker]
        if not speakers:
            return "Unknown Speaker"
        return Counter(speakers).most_common(1)[0][0]

    @staticmethod
    def _attaches_to_previous(text: str) -> bool:
        plain_text = text
        if plain_text.startswith("[") and "]" in plain_text:
            plain_text = plain_text.split("]", 1)[1]
        if plain_text.endswith("[/]"):
            plain_text = plain_text[:-3]
        return plain_text != "" and all(char in punctuation for char in plain_text)
