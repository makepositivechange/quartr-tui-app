from time import monotonic

from app.models.model import Entry, normalize_transcript_text
from .word import Word, Paragraph


class TranscriptStore:
    def __init__(self) -> None:
        self.words: dict[float, Word] = {}
        self.paragraphs: dict[str, Paragraph] = {}

    def add_entry(self, entry: Entry) -> None:
        self._remove_word(entry.s)
        word = Word(entry.s, entry.e, entry.t, entry.S, entry.p)
        self.words[word.s] = word

        if entry.p not in self.paragraphs:
            self.paragraphs[entry.p] = Paragraph(entry.p)

        self.paragraphs[entry.p].add(word)

    def word_update(self, s: float, text: str) -> None:
        normalized = normalize_transcript_text(text)
        if s in self.words and normalized is not None:
            word = self.words[s]
            if word.text == normalized:
                return

            word.text = normalized
            word.mark_refined("bold black on yellow")

    def word_delete(self, s: float) -> None:
        self._remove_word(s)

    def word_insert(self, s: float, e: float, text: str) -> None:
        normalized = normalize_transcript_text(text)
        if normalized is None:
            return

        self._remove_word(s)
        paragraph_id = self._find_paragraph_for_time(s)
        speaker = self._find_speaker_for_time(s, paragraph_id)
        word = Word(s, e, normalized, speaker, paragraph_id)
        word.mark_refined("bold black on green")
        self.words[s] = word

        if paragraph_id not in self.paragraphs:
            self.paragraphs[paragraph_id] = Paragraph(paragraph_id)

        self.paragraphs[paragraph_id].add(word)

    def paragraph_split(self, split_time: float) -> None:
        for p in list(self.paragraphs.values()):
            before = [w for w in p.words if w.s < split_time]
            after = [w for w in p.words if w.s >= split_time]

            if before and after:
                new_id = f"{p.id}_split"
                new_p = Paragraph(new_id)

                new_p.words = after
                p.words = before
                for word in new_p.words:
                    word.p_id = new_id

                self.paragraphs[new_id] = new_p

    def render(self) -> list[str]:
        lines: list[str] = []
        now = monotonic()

        paragraphs = sorted(
            self.paragraphs.values(),
            key=lambda p: min(w.s for w in p.words) if p.words else 0
        )

        for p in paragraphs:
            text = p.render(now).strip()
            if not text:
                continue

            speaker = p.speaker()
            lines.append(f"[bold cyan]Speaker {speaker}:[/]")
            lines.append(text)
            lines.append("")

        return lines

    def has_active_highlights(self) -> bool:
        now = monotonic()
        return any(word.has_active_highlight(now) for word in self.words.values())

    def _find_paragraph_for_time(self, timestamp: float) -> str:
        best_match: tuple[float, str] | None = None

        for paragraph in self.paragraphs.values():
            if not paragraph.words:
                continue

            starts = [word.s for word in paragraph.words]
            ends = [word.e for word in paragraph.words]
            start = min(starts)
            end = max(ends)

            if start <= timestamp <= end:
                return paragraph.id

            distance = min(abs(timestamp - start), abs(timestamp - end))
            if best_match is None or distance < best_match[0]:
                best_match = (distance, paragraph.id)

        if best_match is not None:
            return best_match[1]

        return "dynamic"

    def _find_speaker_for_time(self, timestamp: float, paragraph_id: str) -> str | None:
        candidates: list[Word] = []

        if paragraph_id in self.paragraphs:
            candidates.extend(self.paragraphs[paragraph_id].words)

        if not candidates:
            candidates.extend(self.words.values())

        if not candidates:
            return None

        closest = min(candidates, key=lambda word: abs(word.s - timestamp))
        return closest.speaker

    def _remove_word(self, s: float) -> None:
        if s not in self.words:
            return

        word = self.words.pop(s)
        if word.p_id in self.paragraphs:
            self.paragraphs[word.p_id].remove(s)
