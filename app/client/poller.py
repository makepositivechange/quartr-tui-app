import asyncio
import random
from typing import final

import httpx


@final
class AsyncPoller:
    def __init__(
        self,
        url: str,
        timeout: int= 5,
        max_retries: int=3,
        interval: float=2.0,
        base_interval: float=1.0,
        min_interval: float=1.0,
        max_interval: float=5.0,
        backoff_factor: float=0.5,
    ) -> None:
        self.url = url
        self.timeout = timeout
        self.max_retries = max_retries
        self.interval = interval
        self.current_interval = base_interval
        self.min_interval = min_interval
        self.max_interval = max_interval
        self.backoff_factor = backoff_factor
        self.byte_offset = 0
        self.last_response: bytes | None = None
        self.last_error: str | None = None

    async def poll(self, client: httpx.AsyncClient) -> str | None:
        retries = 0

        while retries <= self.max_retries:
            try:
                headers = {"Range": f"bytes={self.byte_offset}-"}
                response = await client.get(self.url, timeout=self.timeout, headers=headers)

                if response.status_code == httpx.codes.REQUESTED_RANGE_NOT_SATISFIABLE:
                    self._sync_offset_from_range(response.headers.get("Content-Range"))
                    self.last_error = None
                    self._decrease_interval_for_idle()
                    return None

                response.raise_for_status()
                body = response.content
                new_data: str | None = None
                self.last_error = None

                if response.status_code == httpx.codes.PARTIAL_CONTENT:
                    if body:
                        new_data = self._decode_chunk(response, body)
                        self.byte_offset += len(body)
                        self.last_response = (self.last_response or b"") + body
                else:
                    new_data = self._extract_delta(response, body)

                if new_data:
                    self._increase_poll_frequency()
                else:
                    self._decrease_interval_for_idle()

                return new_data
            except (httpx.RequestError, httpx.TimeoutException) as error:
                if retries == self.max_retries:
                    self.last_error = f"Polling failed: {error}"
                    self._increase_interval()
                    return None

                retries += 1

            except httpx.HTTPStatusError as error:
                self.last_error = f"Unexpected HTTP status: {error}"
                self._increase_interval()
                return None

    def _increase_interval(self) -> None:
        self.current_interval = min(
            self.max_interval,
            self.current_interval * (self.backoff_factor + random.random()),
        )

    def _increase_poll_frequency(self) -> None:
        self.current_interval = max(
            self.min_interval,
            self.current_interval / 2,
        )

    def _decrease_interval_for_idle(self) -> None:
        self.current_interval = min(
            self.max_interval,
            self.current_interval * 1.5,
        )

    def _extract_delta(self, response: httpx.Response, body: bytes) -> str | None:
        if not body:
            self.last_response = body
            self.byte_offset = 0
            return None

        new_data: bytes
        if self.last_response is not None and body.startswith(self.last_response):
            new_data = body[len(self.last_response):]
        elif self.byte_offset <= len(body):
            new_data = body[self.byte_offset:]
        else:
            new_data = body

        self.last_response = body
        self.byte_offset = len(body)

        if not new_data:
            return None

        return self._decode_chunk(response, new_data)

    @staticmethod
    def _decode_chunk(response: httpx.Response, body: bytes) -> str:
        encoding = response.encoding or "utf-8"
        return body.decode(encoding, errors="replace")

    def _sync_offset_from_range(self, content_range: str | None) -> None:
        self.last_response = None

        if not content_range or "/" not in content_range:
            self.byte_offset = 0
            return

        _, _, size = content_range.partition("/")
        if size == "*":
            self.byte_offset = 0
            return

        try:
            self.byte_offset = int(size)
        except ValueError:
            self.byte_offset = 0

    async def run(self):
        async with httpx.AsyncClient() as client:
            while True:
                await self.poll(client)
                await asyncio.sleep(self.current_interval)
