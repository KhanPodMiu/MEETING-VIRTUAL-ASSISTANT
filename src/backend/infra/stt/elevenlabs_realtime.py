"""RealtimeTranscriber on the ElevenLabs realtime speech-to-text WebSocket.

Captures the microphone with sounddevice, streams PCM to ElevenLabs, and reports events:
ready, level, partial, committed, paused, resumed, stopping. The raw audio is saved as WAV.
"""

import asyncio
import base64
import json
import logging
import os
import wave
from pathlib import Path
from queue import Empty, Full, Queue
from time import monotonic

import numpy as np
import sounddevice as sd
from websockets.asyncio.client import connect

from ...domain.transcript import ActiveClock
from ...ports import EventSink

LOGGER = logging.getLogger(__name__)

SAMPLE_RATE = 44100
BLOCK_SIZE = 4410  # 0.1 s
MAX_SECONDS = 3000  # one run, paused time included
FINAL_WAIT_SECONDS = 2
URL = (
    "wss://api.elevenlabs.io/v1/speech-to-text/realtime"
    "?model_id=scribe_v2_realtime&audio_format=pcm_44100&commit_strategy=vad"
)
LANGUAGES = {"vi", "en"}


def audio_level(block: np.ndarray) -> dict:
    """Loudness of one int16 block: level 0-100 and dBFS (floored at -60)."""
    samples = block.astype(np.float32) / 32768.0
    rms = float(np.sqrt(np.mean(samples**2)))
    dbfs = 20 * np.log10(max(rms, 1e-10))
    level = float(np.clip((dbfs + 60) / 60 * 100, 0, 100))
    return {"type": "level", "level": round(level, 1), "dbfs": round(max(dbfs, -60), 1)}


def save_wav(path: Path, blocks: list[np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        for block in blocks:
            wav_file.writeframesraw(block.astype("<i2", copy=False).tobytes())


class ElevenLabsRealtimeTranscriber:
    def __init__(self, api_key_env: str = "ELEVENLABS_API_KEY"):
        self._api_key_env = api_key_env

    async def stream(
        self,
        on_event: EventSink,
        language: str,
        stop: asyncio.Event,
        pause: asyncio.Event,
        audio_path: Path | None = None,
    ) -> str:
        if language not in LANGUAGES:
            raise ValueError("Ngôn ngữ chưa được hỗ trợ.")
        # Read at call time: a key saved in Settings works without a restart.
        api_key = os.getenv(self._api_key_env, "").strip()
        if not api_key:
            raise ValueError(f"Chưa có {self._api_key_env}. Hãy nhập trong Cài đặt.")
        run = _StreamRun(on_event, stop, pause)
        try:
            return await run.execute(f"{URL}&language_code={language}", api_key)
        finally:
            if audio_path is not None and run.recorded:
                save_wav(audio_path, run.recorded)


class _StreamRun:
    """The state of one microphone-to-transcript run."""

    def __init__(self, on_event: EventSink, stop: asyncio.Event, pause: asyncio.Event):
        self.on_event, self.stop, self.pause = on_event, stop, pause
        self.queue: Queue = Queue(maxsize=50)
        self.recorded: list[np.ndarray] = []
        self.committed: list[str] = []
        self.audio_lost = False
        self.clock = ActiveClock()
        self.speech_start: float | None = None  # when the first partial of the current sentence arrived
        self.last_end = 0.0

    # ---- microphone (runs on the sounddevice thread) ----

    def on_audio(self, indata, frames, time_info, status) -> None:
        if status.input_overflow:
            self.audio_lost = True
        block = indata.copy()
        self.recorded.append(block)  # the real audio is kept for the WAV
        try:
            self.queue.put_nowait(block)
        except Full:
            self.audio_lost = True

    # ---- provider connection ----

    async def send_pcm(self, connection, pcm: bytes, commit: bool = False) -> None:
        await connection.send(
            json.dumps(
                {
                    "message_type": "input_audio_chunk",
                    "audio_base_64": base64.b64encode(pcm).decode("ascii"),
                    "sample_rate": SAMPLE_RATE,
                    "commit": commit,
                }
            )
        )

    async def drain(self, connection) -> None:
        """Send audio captured before a pause or stop, so no speech is lost."""
        while True:
            try:
                block = self.queue.get_nowait()
            except Empty:
                return
            await self.send_pcm(connection, block.astype("<i2", copy=False).tobytes())

    async def receive(self, connection) -> None:
        async for raw in connection:
            message = json.loads(raw)
            kind = message.get("message_type")
            text = message.get("text", "")
            if kind == "partial_transcript":
                if self.speech_start is None:
                    self.speech_start = self.clock.seconds()
                await self.on_event({"type": "partial", "text": text})
            elif kind == "committed_transcript":
                if text:
                    await self.on_event(self.commit(text))
            elif kind == "warning":
                LOGGER.warning("ElevenLabs: %s", message.get("warning"))
            elif message.get("error") or kind == "error" or str(kind).endswith("_error"):
                raise RuntimeError(f"ElevenLabs: {kind}: {message.get('error', message.get('message', ''))}")

    def commit(self, text: str) -> dict:
        self.committed.append(text)
        # shortcut: times come from our own clock when VAD commits, so the end lags the real speech
        # end by the silence delay. Upgrade to the provider's word timestamps if they become available.
        end = self.clock.seconds()
        start = self.speech_start if self.speech_start is not None else self.last_end
        if end is not None:
            start = min(start, end)
            self.last_end = end
        self.speech_start = None
        return {
            "type": "committed",
            "id": f"seg_{len(self.committed):03d}",
            "text": text,
            "start_seconds": None if end is None else round(start, 2),
            "end_seconds": None if end is None else round(end, 2),
        }

    def check_audio(self) -> None:
        if self.audio_lost:
            raise RuntimeError("Âm thanh bị mất do tràn hoặc hàng đợi đầy.")

    # ---- the run ----

    async def execute(self, url: str, api_key: str) -> str:
        async with connect(url, additional_headers={"xi-api-key": api_key}, open_timeout=15, close_timeout=5) as connection:
            # The microphone only opens once the provider confirmed the session.
            first = json.loads(await asyncio.wait_for(connection.recv(), timeout=15))
            if first.get("message_type") != "session_started":
                raise RuntimeError(f"Không mở được phiên: {first}")

            receiver = asyncio.create_task(self.receive(connection))
            try:
                with sd.InputStream(
                    samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=BLOCK_SIZE, callback=self.on_audio
                ) as microphone:
                    await self.capture(connection, microphone, receiver)

                await self.on_event({"type": "stopping", "message": "Đã dừng microphone. Đang xử lý phần cuối…"})
                self.check_audio()
                await self.drain(connection)
                await self.send_pcm(connection, b"", commit=True)
                # Bounded wait for the last commit, not a guaranteed final acknowledgement.
                await asyncio.sleep(FINAL_WAIT_SECONDS)
                if receiver.done():
                    await receiver
            finally:
                receiver.cancel()
                await asyncio.gather(receiver, return_exceptions=True)
        return "\n".join(self.committed)

    async def capture(self, connection, microphone, receiver: asyncio.Task) -> None:
        started_at = monotonic()
        self.clock.start()
        paused = False
        await self.on_event({"type": "ready", "message": "Đang nhận diện. Có thể tạm dừng hoặc dừng."})

        while not self.stop.is_set() and monotonic() - started_at < MAX_SECONDS:
            if receiver.done():  # the receiver failed or the connection closed
                await receiver
                raise RuntimeError("Kết nối nhận transcript đã đóng.")
            self.check_audio()

            if self.pause.is_set() != paused:
                paused = self.pause.is_set()
                if paused:
                    self.clock.pause()
                    microphone.stop()
                    await self.drain(connection)
                else:
                    self.clock.resume()
                    microphone.start()
                await self.on_event(
                    {
                        "type": "paused" if paused else "resumed",
                        "message": "Đã tạm dừng microphone. Các câu trước đó vẫn được giữ."
                        if paused
                        else "Đã tiếp tục nhận diện.",
                    }
                )

            if paused:
                # Silence keeps the provider session alive and lets VAD commit the last sentence.
                await self.send_pcm(connection, bytes(BLOCK_SIZE * 2))
                await asyncio.sleep(BLOCK_SIZE / SAMPLE_RATE)
                continue

            try:
                block = self.queue.get_nowait()
            except Empty:
                await asyncio.sleep(0.01)
                continue
            await self.on_event(audio_level(block))
            await self.send_pcm(connection, block.astype("<i2", copy=False).tobytes())
