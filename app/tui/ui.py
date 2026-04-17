from textual.app import App, ComposeResult
from textual.timer import Timer
from textual.widgets import RichLog
from dotenv import load_dotenv
import asyncio
import httpx
import json
import os
from typing import Any, final, override

from app.client.poller import AsyncPoller
from app.respository.transcript import TranscriptStore
from app.service.processor import EventProcessor

_ = load_dotenv()

@final
class Transcript(App[None]):
    def __init__(self, *args: Any, **kwargs: Any) -> None: # pyright: ignore [reportAny, reportExplicitAny]
        super().__init__(*args, **kwargs) # pyright: ignore [reportAny]
        self.log_view = RichLog(wrap=True, markup=True, min_width=20)
        self.store = TranscriptStore()
        self.processor = EventProcessor(self.store)
        self.pending_payload = ""
        self.display_mode = "message"
        self.highlight_timer: Timer | None = None
    
    @override
    def compose(self) -> ComposeResult:
        yield self.log_view
    
    def on_mount(self) -> None:
        self._show_message("Waiting for server...")
        self.highlight_timer = self.set_interval(0.25, self._refresh_highlights, pause=True)
        _= self.run_worker(self.run_transcript(), exclusive=True)
    
    async def run_transcript(self) -> None:
        transcript_url = os.getenv("URL")
        if transcript_url is None:
            self._show_message("Missing URL in environment.")
            return

        poller = AsyncPoller(transcript_url)

        async with httpx.AsyncClient() as client:
            self._show_message("Starting source...")
            await self._prime_source(client)
            self._show_message("Connected. Waiting for readings...")

            while True:
                payload = await poller.poll(client)
                if payload:
                    self._process_payload(payload)
                elif poller.last_error is not None:
                    self._show_message(poller.last_error)
                await asyncio.sleep(poller.current_interval)

    async def _prime_source(self, client: httpx.AsyncClient) -> None:
        status_url = os.getenv("STATUS_URL")
        if status_url is None:
            return

        try:
            timeout = httpx.Timeout(connect=5.0, read=1.0, write=5.0, pool=5.0)
            async with client.stream("GET", status_url, timeout=timeout) as response:
                response.raise_for_status() # pyright: ignore [reportUnusedCallResult]
        except httpx.ReadTimeout:
            pass
        except httpx.HTTPError as error:
            self._show_message(f"Source startup failed: {error}")

    def _process_payload(self, payload: str) -> None:
        combined_payload = f"{self.pending_payload}{payload}"
        if not combined_payload.strip():
            return

        processed_count = 0

        try:
            processed_count = self.processor.process_data(json.loads(combined_payload)) # pyright: ignore [reportAny]
            self.pending_payload = ""
        except ValueError:
            pending_fragment = ""
            lines = combined_payload.splitlines(keepends=True)
            if lines and not lines[-1].endswith(("\n", "\r")):
                pending_fragment = lines.pop()

            for raw_line in lines:
                line = raw_line.strip()
                if not line:
                    continue

                if line.startswith("data:"):
                    line = line[5:].strip()
                    if not line:
                        continue

                try:
                    processed_count += self.processor.process_line(line)
                except ValueError:
                    self.pending_payload = pending_fragment
                    self._render_raw_payload(combined_payload)
                    return

            self.pending_payload = pending_fragment
            if processed_count == 0 and self.pending_payload:
                return

        if processed_count > 0:
            self._render_transcript()
            return

        self._render_raw_payload(combined_payload)

    def _render_transcript(self) -> None:
        self.display_mode = "transcript"
        lines = self.store.render()
        _= self.log_view.clear()

        if not lines:
            _= self.log_view.write("Connected. Waiting for readings...")
            self._pause_highlight_refresh()
            return

        for line in lines:
            _= self.log_view.write(line)

        if self.store.has_active_highlights():
            self._resume_highlight_refresh()
        else:
            self._pause_highlight_refresh()

    def _render_raw_payload(self, payload: str) -> None:
        self.display_mode = "raw"
        self._pause_highlight_refresh()
        _= self.log_view.clear()
        for line in payload.strip().splitlines() or ["Connected, but payload was empty."]:
            _= self.log_view.write(line)

    def _show_message(self, message: str) -> None:
        self.display_mode = "message"
        self._pause_highlight_refresh()
        _= self.log_view.clear()
        _= self.log_view.write(message)

    def _refresh_highlights(self) -> None:
        if self.display_mode != "transcript":
            self._pause_highlight_refresh()
            return

        if not self.store.has_active_highlights():
            self._pause_highlight_refresh()
            self._render_transcript()
            return

        self._render_transcript()

    def _pause_highlight_refresh(self) -> None:
        if self.highlight_timer is not None:
            self.highlight_timer.pause()

    def _resume_highlight_refresh(self) -> None:
        if self.highlight_timer is not None:
            self.highlight_timer.resume()
