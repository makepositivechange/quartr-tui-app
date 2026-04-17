import asyncio
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.client.poller import AsyncPoller


def make_response(
    status_code: int,
    body: bytes = b"",
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    return httpx.Response(
        status_code=status_code,
        content=body,
        headers=headers,
        request=httpx.Request("GET", "https://example.com/stream"),
    )


class FakeClient:
    def __init__(self, responses: list[object]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, int, dict[str, str]]] = []

    async def get(self, url: str, timeout: int, headers: dict[str, str]) -> httpx.Response:
        self.calls.append((url, timeout, headers))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class FakeAsyncClientContext:
    async def __aenter__(self) -> object:
        return object()

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


class LoopExit(Exception):
    pass


def test_poll_handles_partial_content_and_updates_offset() -> None:
    poller = AsyncPoller("https://example.com/stream", base_interval=4.0, min_interval=1.0)
    client = FakeClient([make_response(httpx.codes.PARTIAL_CONTENT, b"hello")])

    result = asyncio.run(poller.poll(client))

    assert result == "hello"
    assert poller.byte_offset == 5
    assert poller.last_response == b"hello"
    assert poller.current_interval == 2.0
    assert client.calls == [
        ("https://example.com/stream", 5, {"Range": "bytes=0-"})
    ]


def test_poll_extracts_delta_from_full_response() -> None:
    poller = AsyncPoller("https://example.com/stream")
    client = FakeClient(
        [
            make_response(httpx.codes.OK, b"hello"),
            make_response(httpx.codes.OK, b"hello world"),
        ]
    )

    first = asyncio.run(poller.poll(client))
    second = asyncio.run(poller.poll(client))

    assert first == "hello"
    assert second == " world"
    assert poller.byte_offset == 11
    assert poller.last_response == b"hello world"


def test_poll_handles_requested_range_not_satisfiable() -> None:
    poller = AsyncPoller("https://example.com/stream")
    client = FakeClient(
        [
            make_response(
                httpx.codes.REQUESTED_RANGE_NOT_SATISFIABLE,
                headers={"Content-Range": "bytes */10"},
            )
        ]
    )

    result = asyncio.run(poller.poll(client))

    assert result is None
    assert poller.byte_offset == 10
    assert poller.last_response is None
    assert poller.current_interval == 1.5


def test_poll_sets_error_after_retry_exhaustion() -> None:
    poller = AsyncPoller("https://example.com/stream", max_retries=2, base_interval=2.0)
    client = FakeClient(
        [
            httpx.RequestError("boom"),
            httpx.TimeoutException("slow"),
            httpx.RequestError("still broken"),
        ]
    )

    with patch("app.client.poller.random.random", return_value=1.0):
        result = asyncio.run(poller.poll(client))

    assert result is None
    assert poller.last_error == "Polling failed: still broken"
    assert poller.current_interval == 3.0


def test_poll_handles_http_status_error() -> None:
    poller = AsyncPoller("https://example.com/stream", base_interval=2.0)
    client = FakeClient([make_response(httpx.codes.INTERNAL_SERVER_ERROR, b"fail")])

    with patch("app.client.poller.random.random", return_value=1.0):
        result = asyncio.run(poller.poll(client))

    assert result is None
    assert poller.last_error is not None
    assert poller.last_error.startswith("Unexpected HTTP status:")
    assert poller.current_interval == 3.0


def test_extract_delta_handles_empty_body_and_offset_past_body() -> None:
    poller = AsyncPoller("https://example.com/stream")
    response = make_response(httpx.codes.OK)

    assert poller._extract_delta(response, b"") is None
    assert poller.byte_offset == 0
    assert poller.last_response == b""

    poller.byte_offset = 10
    assert poller._extract_delta(response, b"tiny") == "tiny"
    assert poller.byte_offset == 4


def test_sync_offset_from_range_handles_missing_and_invalid_values() -> None:
    poller = AsyncPoller("https://example.com/stream")

    poller._sync_offset_from_range(None)
    assert poller.byte_offset == 0

    poller._sync_offset_from_range("bytes */*")
    assert poller.byte_offset == 0

    poller._sync_offset_from_range("bytes */not-a-number")
    assert poller.byte_offset == 0


def test_run_polls_and_sleeps() -> None:
    poller = AsyncPoller("https://example.com/stream")
    poller.poll = AsyncMock(return_value=None)  # type: ignore[method-assign]

    async def fake_sleep(_: float) -> None:
        raise LoopExit

    with patch("app.client.poller.httpx.AsyncClient", return_value=FakeAsyncClientContext()):
        with patch("app.client.poller.asyncio.sleep", side_effect=fake_sleep):
            with pytest.raises(LoopExit):
                asyncio.run(poller.run())

    poller.poll.assert_awaited_once()
