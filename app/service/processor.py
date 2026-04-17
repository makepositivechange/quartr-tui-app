import json
from typing import Protocol

from app.models.model import Entry, Refinement


class TranscriptStoreProtocol(Protocol):
    def add_entry(self, entry: Entry) -> None: ...
    def word_update(self, s: float, text: str) -> None: ...
    def word_delete(self, s: float) -> None: ...
    def word_insert(self, s: float, e: float, text: str) -> None: ...
    def paragraph_split(self, split_time: float) -> None: ...


class EventProcessor:
    def __init__(self, store: TranscriptStoreProtocol) -> None:
        self.store: TranscriptStoreProtocol = store

    def process_line(self, line: str) -> int:
        data: object = json.loads(line)
        return self.process_data(data)

    def process_data(self, data: object) -> int:
        if isinstance(data, list):
            return sum(self.process_data(item) for item in data)

        if not isinstance(data, dict):
            return 0

        if "i" in data:
            self.apply_refinement(Refinement.model_validate(data))
            return 1

        if "t" in data:
            self.store.add_entry(Entry.model_validate(data))
            return 1

        for key in ("events", "transcript", "items", "data", "results"):
            if key in data:
                return self.process_data(data[key])

        return 0

    def apply_refinement(self, r: Refinement) -> None:
        if r.i == "word-update":
            if r.rt is None:
                return
            self.store.word_update(r.s, r.rt)

        elif r.i == "word-delete":
            self.store.word_delete(r.s)

        elif r.i == "word-insert":
            if r.e is None or r.rt is None:
                return
            self.store.word_insert(r.s, r.e, r.rt)

        elif r.i == "paragraph-insert":
            self.store.paragraph_split(r.s)
