from app.service.processor import EventProcessor


class StoreSpy:
    def __init__(self) -> None:
        self.entries = []
        self.calls: list[tuple[str, tuple[object, ...]]] = []

    def add_entry(self, entry) -> None:
        self.entries.append(entry)

    def word_update(self, s: float, text: str) -> None:
        self.calls.append(("word_update", (s, text)))

    def word_delete(self, s: float) -> None:
        self.calls.append(("word_delete", (s,)))

    def word_insert(self, s: float, e: float, text: str) -> None:
        self.calls.append(("word_insert", (s, e, text)))

    def paragraph_split(self, split_time: float) -> None:
        self.calls.append(("paragraph_split", (split_time,)))


def test_process_data_handles_nested_containers_and_lists() -> None:
    store = StoreSpy()
    processor = EventProcessor(store)

    processed = processor.process_data(
        {
            "events": [
                {"t": " hello ", "s": 1.0, "e": 1.5, "p": "p1", "S": "A"},
                {"i": "word-update", "s": 1.0, "rt": " fixed "},
                {"data": {"i": "paragraph-insert", "s": 1.1}},
            ]
        }
    )

    assert processed == 3
    assert len(store.entries) == 1
    assert store.entries[0].t == "hello"
    assert store.calls == [
        ("word_update", (1.0, "fixed")),
        ("paragraph_split", (1.1,)),
    ]


def test_process_line_parses_json_and_applies_insert() -> None:
    store = StoreSpy()
    processor = EventProcessor(store)

    processed = processor.process_line('{"i":"word-insert","s":2.0,"e":2.5,"rt":"added"}')

    assert processed == 1
    assert store.calls == [("word_insert", (2.0, 2.5, "added"))]


def test_process_data_ignores_invalid_shapes() -> None:
    store = StoreSpy()
    processor = EventProcessor(store)

    assert processor.process_data("not-a-dict") == 0
    assert processor.process_data({"unknown": []}) == 0
    assert store.entries == []
    assert store.calls == []


def test_apply_refinement_skips_missing_required_values() -> None:
    store = StoreSpy()
    processor = EventProcessor(store)

    assert processor.process_data({"i": "word-update", "s": 1.0}) == 1
    assert processor.process_data({"i": "word-insert", "s": 1.0, "rt": "x"}) == 1

    assert store.calls == []


def test_apply_refinement_deletes_words() -> None:
    store = StoreSpy()
    processor = EventProcessor(store)

    processor.process_data({"i": "word-delete", "s": 5.0})

    assert store.calls == [("word_delete", (5.0,))]
