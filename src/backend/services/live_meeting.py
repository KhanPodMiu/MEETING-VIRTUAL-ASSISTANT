"""The live meeting: microphone -> realtime speech-to-text -> agenda tracking and extraction.

LiveMeetingService opens one LiveSession per recording run. The session reports everything
through one `emit` callback (Observer): the WebSocket is just one subscriber that forwards
the envelopes `{type, meeting_id, seq, at, data}` to the app.
"""

import asyncio
import itertools
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress

from ..ai.agenda_tracker import AgendaTracker
from ..core.clock import now
from ..core.errors import InvalidStateError
from ..domain.agenda import AgendaStateMachine
from ..domain.meeting import Meeting, MeetingStatus
from ..domain.session import Artifacts, MeetingSession
from ..domain.transcript import Segment
from ..infra.storage.repositories import MeetingRepository
from ..ports import RealtimeTranscriber
from .extraction_service import ExtractionService
from .session_registry import SessionRegistry

LOGGER = logging.getLogger(__name__)

Emit = Callable[[dict], Awaitable[None]]

# Agenda and extractions are re-checked after this many new sentences: each check is an LLM
# call (time, money, rate limits), so not every sentence. A design assumption; tune it.
ANALYSE_EVERY = 3
# Provider events that change the meeting status.
_STATUS_EVENTS = {"ready": MeetingStatus.LIVE, "resumed": MeetingStatus.LIVE, "paused": MeetingStatus.PAUSED}


def envelope(event_type: str, meeting_id: str, seq: int, data: dict) -> dict:
    return {"type": event_type, "meeting_id": meeting_id, "seq": seq, "at": now(), "data": data}


class LiveMeetingService:
    def __init__(
        self,
        registry: SessionRegistry,
        meetings: MeetingRepository,
        transcriber: RealtimeTranscriber,
        tracker: AgendaTracker,
        extractions: ExtractionService,
    ):
        self.registry = registry
        self.meetings = meetings
        self.transcriber = transcriber
        self.tracker = tracker
        self.extractions = extractions
        # One microphone per laptop: two runs must never overlap.
        self.microphone = asyncio.Lock()

    def open(self, meeting_id: str, emit: Emit) -> "LiveSession":
        session = self.registry.get(meeting_id)
        with session:
            if session.meeting.status != MeetingStatus.READY or self.microphone.locked():
                raise InvalidStateError("Hãy xác nhận agenda trước khi bắt đầu; mỗi lúc chỉ ghi âm một cuộc họp.")
        return LiveSession(self, session, emit)


class LiveSession:
    def __init__(self, service: LiveMeetingService, session: MeetingSession, emit: Emit):
        self._service = service
        self._session = session
        self._emit = emit
        self._seq = itertools.count(1)
        self._stop = asyncio.Event()
        self._pause = asyncio.Event()
        self._committed = 0
        self._analysis: asyncio.Task | None = None
        self._agenda_cursor = 0  # how many sentences the agenda checks covered

    # ---- commands from the app ----

    def handle(self, command: str | None) -> None:
        if command == "stop":
            self._stop.set()
        elif not self._stop.is_set():
            if command == "pause":
                self._pause.set()
            elif command == "resume":
                self._pause.clear()

    # ---- the run ----

    async def run(self, until: asyncio.Future) -> None:
        """Record and transcribe until the user stops, the provider fails or `until` finishes
        (the app disconnected: then only the WAV is kept and the meeting goes back to ready)."""
        async with self._service.microphone:
            audio_path, language = await self._begin()
            stream = asyncio.create_task(
                self._service.transcriber.stream(self._on_event, language, self._stop, self._pause, audio_path)
            )
            try:
                await asyncio.wait({stream, until}, return_when=asyncio.FIRST_COMPLETED)
                if until.done():
                    return
                transcript = (await stream).strip()  # re-raises a stream failure
                if not transcript:
                    raise ValueError(
                        "Chưa có câu nào được chốt. Hãy thử lại và ngừng nói vài giây trước khi phiên kết thúc."
                    )
                await self._finish(transcript)
            except Exception as exc:
                await self.send("error", {"code": getattr(exc, "code", "LIVE_FAILED"), "message": str(exc)})
            finally:
                # The run itself may be cancelled (server shutdown, client gone), so the meeting is
                # reset in memory first and nothing below may be skipped by a CancelledError.
                snapshot = self._abandon_if_unfinished()
                tasks = [t for t in (stream, self._analysis) if t is not None]
                for task in tasks:
                    task.cancel()
                if snapshot is not None:
                    with suppress(Exception, asyncio.CancelledError):
                        await asyncio.shield(asyncio.to_thread(self._service.meetings.save, snapshot))
                with suppress(asyncio.CancelledError):
                    await asyncio.gather(*tasks, return_exceptions=True)

    async def send(self, event_type: str, data: dict) -> None:
        with suppress(Exception):  # a closed socket must not stop the recording
            await self._emit(envelope(event_type, self._session.id, next(self._seq), data))

    async def _begin(self):
        session = self._session
        with session:
            meeting = session.meeting
            meeting.move_to(MeetingStatus.LIVE)
            meeting.started_at, meeting.ended_at = now(), None
            session.reset_transcript()
            session.path(Artifacts.LIVE_TRANSCRIPT).write_text("", encoding="utf-8")
            snapshot = meeting.model_copy()
            audio_path = session.path(Artifacts.AUDIO)
        await asyncio.to_thread(self._service.meetings.save, snapshot)
        return audio_path, snapshot.language

    async def _finish(self, transcript: str) -> None:
        session = self._session
        ended_at = now()
        with session:
            session.path(Artifacts.TRANSCRIPT).write_text(transcript, encoding="utf-8")
            session.transcript_text = transcript
            session.meeting.ended_at = ended_at
            session.meeting.move_to(MeetingStatus.PROCESSING)
            segments = list(session.transcript)
            snapshot = session.meeting.model_copy()
        await asyncio.to_thread(self._service.meetings.save_transcript, session.id, segments, transcript, ended_at)
        await asyncio.to_thread(self._service.meetings.save, snapshot)
        await self.send("done", {"transcript": transcript, "segments": [s.model_dump(mode="json") for s in segments]})

    def _abandon_if_unfinished(self) -> Meeting | None:
        """A run that did not finish leaves the meeting ready to start again; returns what to save."""
        with self._session:
            meeting = self._session.meeting
            if not meeting.is_live:
                return None
            meeting.move_to(MeetingStatus.READY)
            meeting.started_at = meeting.ended_at = None
            return meeting.model_copy()

    # ---- transcriber events ----

    async def _on_event(self, event: dict) -> None:
        event = dict(event)
        kind = event.pop("type")
        if kind == "committed":
            await self._on_sentence(event)
            return
        if (status := _STATUS_EVENTS.get(kind)) is not None:
            await self._set_status(status)
        await self.send(kind, event)

    async def _set_status(self, status: MeetingStatus) -> None:
        with self._session:
            meeting = self._session.meeting
            if meeting.status == status:
                return
            meeting.move_to(status)
            snapshot = meeting.model_copy()
        await asyncio.to_thread(self._service.meetings.save, snapshot)

    async def _on_sentence(self, event: dict) -> None:
        session = self._session
        with session:
            segment = Segment.create(
                session.id,
                int(event["id"].removeprefix("seg_")),
                event["text"],
                session.meeting.language,
                event["start_seconds"],
                event["end_seconds"],
            )
            session.transcript.append(segment)
            # The sentence is already in memory, so a disk error must not stop the transcript.
            with suppress(OSError), session.path(Artifacts.LIVE_TRANSCRIPT).open("a", encoding="utf-8") as live:
                start = "" if segment.start_seconds is None else segment.start_seconds
                live.write(f"{segment.id}\t{start}\t{' '.join(segment.text.split())}\n")
        await self.send("segment", segment.model_dump(mode="json"))

        self._committed += 1
        idle = self._analysis is None or self._analysis.done()
        if self._committed % ANALYSE_EVERY == 0 and idle:
            self._analysis = asyncio.create_task(self._analyse())

    # ---- analysis (one at a time, so a meeting makes at most one LLM call at once) ----

    async def _analyse(self) -> None:
        await self._track_agenda()
        await self._extract()

    async def _track_agenda(self) -> None:
        session = self._session
        with session:
            agenda = [item.model_copy() for item in session.agenda]
            segments = list(session.transcript)
        cursor = self._agenda_cursor
        try:
            proposals = await asyncio.to_thread(self._service.tracker.propose, agenda, segments, cursor)
        except Exception:  # an LLM outage must not stop the transcript
            LOGGER.warning("Agenda tracking failed", exc_info=True)
            return  # the cursor stays, so the next check covers these lines too
        self._agenda_cursor = len(segments)
        new_ids = {s.id for s in segments[cursor:]}
        with session:
            events = AgendaStateMachine.apply(session.agenda, proposals, segments, now(), new_ids)
        for data in events:
            await self.send("agenda.item_state", data)

    async def _extract(self) -> None:
        try:
            events = await asyncio.to_thread(self._service.extractions.extract_new, self._session)
        except Exception:  # an LLM outage must not stop the transcript
            LOGGER.warning("Live extraction failed", exc_info=True)
            return  # the ledger cursor stays, so the next pass covers these lines too
        for kind, payload in events:
            await self.send(kind, payload.model_dump(mode="json"))


