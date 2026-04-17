import asyncio
from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest

from app.tui.ui import Transcript


class FakeLog:
    def __init__(self) -> None:
        self.messages: list[str] = []
        self.clear_calls = 0

    def clear(self) -> None:
        self.clear_calls += 1

    def write(self, value: str) -> None:
        self.messages.append(value)


class FakeTimer:
    def __init__(self) -> None:
        self.paused = 0
        self.resumed = 0

    def pause(self) -> None:
        self.paused += 1

    def resume(self) -> None:
        self.resumed += 1


class FakeResponseContext:
    def __init__(self, response: object) -> None:
        self.response = response

    async def __aenter__(self) -> object:
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


class FakePrimeClient:
    def __init__(self, response: object) -> None:
        self.response = response
        self.calls: list[tuple[str, str, httpx.Timeout]] = []

    def stream(self, method: str, url: str, timeout: httpx.Timeout) -> FakeResponseContext:
        self.calls.append((method, url, timeout))
        return FakeResponseContext(self.response)


class FakeAsyncClientContext:
    async def __aenter__(self) -> object:
        return object()

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


class LoopExit(Exception):
    pass


def make_transcript() -> Transcript:
    transcript = Transcript()
    transcript.log_view = FakeLog()
    transcript.highlight_timer = FakeTimer()
    return transcript


def test_compose_yields_log_view_and_on_mount_sets_timer_and_worker() -> None:
    transcript = make_transcript()
    transcript._show_message = Mock()  # type: ignore[method-assign]
    transcript.set_interval = Mock(return_value=FakeTimer())  # type: ignore[method-assign]
    transcript.run_worker = Mock(return_value="worker")  # type: ignore[method-assign]
    transcript.run_transcript = Mock(return_value="job")  # type: ignore[method-assign]

    assert list(transcript.compose()) == [transcript.log_view]

    transcript.on_mount()

    transcript._show_message.assert_called_once_with("Waiting for server...")
    transcript.set_interval.assert_called_once_with(0.25, transcript._refresh_highlights, pause=True)
    transcript.run_worker.assert_called_once_with("job", exclusive=True)
    assert transcript.highlight_timer is not None


def test_process_payload_renders_transcript_for_complete_json() -> None:
    transcript = make_transcript()
    transcript.pending_payload = " "
    transcript.processor = Mock()
    transcript.processor.process_data.return_value = 1
    transcript._render_transcript = Mock()  # type: ignore[method-assign]
    transcript._render_raw_payload = Mock()  # type: ignore[method-assign]

    transcript._process_payload('{"events":[]}')

    transcript.processor.process_data.assert_called_once_with({"events": []})
    assert transcript.pending_payload == ""
    transcript._render_transcript.assert_called_once()
    transcript._render_raw_payload.assert_not_called()


def test_process_payload_handles_stream_lines_and_pending_fragment() -> None:
    transcript = make_transcript()
    transcript.processor = Mock()
    transcript.processor.process_line.return_value = 1
    transcript._render_transcript = Mock()  # type: ignore[method-assign]

    transcript._process_payload('data: {"t":"Hi","s":0,"e":1,"p":"p1"}\n{"t"')

    transcript.processor.process_line.assert_called_once_with('{"t":"Hi","s":0,"e":1,"p":"p1"}')
    assert transcript.pending_payload == '{"t"'
    transcript._render_transcript.assert_called_once()


def test_process_payload_renders_raw_when_line_processing_fails() -> None:
    transcript = make_transcript()
    transcript.processor = Mock()
    transcript.processor.process_line.side_effect = ValueError("bad line")
    transcript._render_raw_payload = Mock()  # type: ignore[method-assign]

    transcript._process_payload("oops\npartial")

    assert transcript.pending_payload == "partial"
    transcript._render_raw_payload.assert_called_once_with("oops\npartial")


def test_render_transcript_shows_waiting_message_when_store_is_empty() -> None:
    transcript = make_transcript()
    transcript.store = Mock()
    transcript.store.render.return_value = []
    transcript.store.has_active_highlights.return_value = False

    transcript._render_transcript()

    assert transcript.display_mode == "transcript"
    assert transcript.log_view.messages == ["Connected. Waiting for readings..."]
    assert transcript.highlight_timer.paused == 1


def test_render_transcript_resumes_timer_when_highlights_are_active() -> None:
    transcript = make_transcript()
    transcript.store = Mock()
    transcript.store.render.return_value = ["Speaker", "Text", ""]
    transcript.store.has_active_highlights.return_value = True

    transcript._render_transcript()

    assert transcript.log_view.messages == ["Speaker", "Text", ""]
    assert transcript.highlight_timer.resumed == 1


def test_render_raw_payload_and_show_message_reset_display() -> None:
    transcript = make_transcript()

    transcript._render_raw_payload("alpha\nbeta")
    assert transcript.display_mode == "raw"
    assert transcript.log_view.messages == ["alpha", "beta"]

    transcript.log_view.messages.clear()
    transcript._show_message("hello")
    assert transcript.display_mode == "message"
    assert transcript.log_view.messages == ["hello"]


def test_refresh_highlights_handles_non_transcript_and_inactive_states() -> None:
    transcript = make_transcript()
    transcript._render_transcript = Mock()  # type: ignore[method-assign]
    transcript.store = Mock()
    transcript.store.has_active_highlights.return_value = False

    transcript.display_mode = "message"
    transcript._refresh_highlights()
    assert transcript.highlight_timer.paused == 1
    transcript._render_transcript.assert_not_called()

    transcript.display_mode = "transcript"
    transcript._refresh_highlights()
    assert transcript.highlight_timer.paused == 2
    transcript._render_transcript.assert_called_once()


def test_refresh_highlights_rerenders_when_highlights_are_active() -> None:
    transcript = make_transcript()
    transcript._render_transcript = Mock()  # type: ignore[method-assign]
    transcript.store = Mock()
    transcript.store.has_active_highlights.return_value = True
    transcript.display_mode = "transcript"

    transcript._refresh_highlights()

    transcript._render_transcript.assert_called_once()


def test_prime_source_handles_missing_timeout_and_http_error() -> None:
    transcript = make_transcript()
    transcript._show_message = Mock()  # type: ignore[method-assign]

    with patch("app.tui.ui.os.getenv", return_value=None):
        asyncio.run(transcript._prime_source(FakePrimeClient(object())))

    transcript._show_message.assert_not_called()

    with patch("app.tui.ui.os.getenv", return_value="https://example.com/status"):
        asyncio.run(transcript._prime_source(FakePrimeClient(httpx.ReadTimeout("slow"))))

    transcript._show_message.assert_not_called()

    response = Mock()
    response.raise_for_status.side_effect = httpx.HTTPError("broken")
    client = FakePrimeClient(response)
    with patch("app.tui.ui.os.getenv", return_value="https://example.com/status"):
        asyncio.run(transcript._prime_source(client))

    transcript._show_message.assert_called_once()
    assert str(transcript._show_message.call_args[0][0]).startswith("Source startup failed:")
    assert client.calls[0][0:2] == ("GET", "https://example.com/status")


def test_run_transcript_shows_missing_url_message() -> None:
    transcript = make_transcript()
    transcript._show_message = Mock()  # type: ignore[method-assign]

    with patch("app.tui.ui.os.getenv", return_value=None):
        asyncio.run(transcript.run_transcript())

    transcript._show_message.assert_called_once_with("Missing URL in environment.")


def test_run_transcript_processes_payload_then_exits() -> None:
    transcript = make_transcript()
    transcript._show_message = Mock()  # type: ignore[method-assign]
    transcript._prime_source = AsyncMock()  # type: ignore[method-assign]
    transcript._process_payload = Mock()  # type: ignore[method-assign]

    poller = Mock()
    poller.current_interval = 0.25
    poller.last_error = None
    poller.poll = AsyncMock(return_value="payload")

    async def fake_sleep(_: float) -> None:
        raise LoopExit

    with patch("app.tui.ui.os.getenv", side_effect=["https://example.com/stream", None]):
        with patch("app.tui.ui.AsyncPoller", return_value=poller):
            with patch("app.tui.ui.httpx.AsyncClient", return_value=FakeAsyncClientContext()):
                with patch("app.tui.ui.asyncio.sleep", side_effect=fake_sleep):
                    with pytest.raises(LoopExit):
                        asyncio.run(transcript.run_transcript())

    transcript._prime_source.assert_awaited_once()
    transcript._process_payload.assert_called_once_with("payload")
    transcript._show_message.assert_any_call("Starting source...")
    transcript._show_message.assert_any_call("Connected. Waiting for readings...")


def test_run_transcript_surfaces_poller_errors() -> None:
    transcript = make_transcript()
    transcript._show_message = Mock()  # type: ignore[method-assign]
    transcript._prime_source = AsyncMock()  # type: ignore[method-assign]

    poller = Mock()
    poller.current_interval = 0.25
    poller.last_error = "Polling failed"
    poller.poll = AsyncMock(return_value=None)

    async def fake_sleep(_: float) -> None:
        raise LoopExit

    with patch("app.tui.ui.os.getenv", side_effect=["https://example.com/stream", None]):
        with patch("app.tui.ui.AsyncPoller", return_value=poller):
            with patch("app.tui.ui.httpx.AsyncClient", return_value=FakeAsyncClientContext()):
                with patch("app.tui.ui.asyncio.sleep", side_effect=fake_sleep):
                    with pytest.raises(LoopExit):
                        asyncio.run(transcript.run_transcript())

    transcript._show_message.assert_any_call("Polling failed")
