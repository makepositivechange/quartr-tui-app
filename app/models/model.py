from typing import Literal, Self

from pydantic import BaseModel, model_validator


INDISCERNIBLE_MARKERS = {"indiscernible", "[indiscernible]"}


def normalize_transcript_text(
    text: str | None,
    original_text: str | None = None,
) -> str | None:
    if text is None:
        return None

    normalized = text.strip()
    if not normalized:
        return ""

    if normalized.lower() not in INDISCERNIBLE_MARKERS:
        return normalized

    if original_text is not None:
        fallback = original_text.strip()
        if fallback and fallback.lower() not in INDISCERNIBLE_MARKERS:
            return fallback

    return "[indiscernible]"


class Entry(BaseModel):
    t: str
    s: float
    e: float
    p: str
    S: str | None = None
    ot: str | None = None

    @model_validator(mode="after")
    def handle_indiscernible(self) -> Self:
        self.ot = normalize_transcript_text(self.ot)
        self.t = normalize_transcript_text(self.t, self.ot) or self.t
        return self


class Refinement(BaseModel):
    s: float
    e: float | None = None
    i: Literal["word-update", "word-delete", "word-insert", "paragraph-insert"]
    rt: str | None = None

    @model_validator(mode="after")
    def normalize_refinement_text(self) -> Self:
        self.rt = normalize_transcript_text(self.rt)
        return self
