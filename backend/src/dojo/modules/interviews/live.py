"""The live interview: one WebSocket for a spoken conversation.

    client                                   server
    {"type": "auth", "token"}          ->
                                       <-    {"type": "ready"}
    {"type": "start"}                  ->
    binary frames (16 kHz mono PCM16)  ->    {"type": "caption", "text"}  (repeated)
    {"type": "stop"}                   ->    {"type": "transcript", ...TranscriptionRead}
    {"type": "answer", position, answer} ->  {"type": "progress", "stage", feedback?}
                                       <-    {"type": "interview", "interview"}

Any step can fail with {"type": "error", "status", "code", "message"}: the same errors
as the REST API, and the connection stays usable. Everything is saved by the same
InterviewService as the REST routes, so a client can switch between the two at any time.

The token travels in the first message, not in the URL: URLs end up in access logs.
"""

import asyncio
import json
import logging
import uuid
from contextlib import suppress
from typing import Any

from anyio import CancelScope, from_thread
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError

from dojo.ai.interview.engine import InterviewEngine
from dojo.ai.interview.settings import InterviewMode
from dojo.ai.interview.state import Turn
from dojo.ai.live import BYTES_PER_SECOND, Captioner, CaptionStream, pcm_to_wav
from dojo.ai.speech import MAX_AUDIO_SECONDS, Transcriber
from dojo.core.database import SessionFactory
from dojo.core.exceptions import ConflictError, DojoError, InvalidInputError, UnauthorizedError
from dojo.modules.auth.dependencies import get_current_user
from dojo.modules.interviews.feedback import write_missing_feedback
from dojo.modules.interviews.schemas import AnswerSubmit, InterviewRead, TranscriptionRead
from dojo.modules.interviews.service import InterviewService

logger = logging.getLogger(__name__)

AUTH_TIMEOUT_SECONDS = 10
CAPTION_EVERY_SECONDS = 0.8  # of new audio
CLOSE_UNAUTHORIZED = 4401
CLOSE_NOT_FOUND = 4404


class LiveInterview:
    def __init__(
        self,
        socket: WebSocket,
        interview_id: uuid.UUID,
        *,
        sessions: SessionFactory,
        engine: InterviewEngine,
        transcriber: Transcriber,
        captioner: Captioner,
    ) -> None:
        self.socket = socket
        self.interview_id = interview_id
        self.sessions = sessions
        self.engine = engine
        self.transcriber = transcriber
        self.captioner = captioner
        self.user_id: uuid.UUID | None = None
        self.take: CaptionStream | None = None  # the answer being spoken, if any
        self.captions: asyncio.Task | None = None
        self.background: set[asyncio.Task] = set()  # hidden feedback being written
        self._sending = asyncio.Lock()

    async def run(self) -> None:
        await self.socket.accept()
        warm_up: asyncio.Task | None = None
        try:
            if not await self._open():
                return
            # The models take seconds to load: do it while the first question is read aloud.
            warm_up = asyncio.create_task(self._warm_up())
            while True:
                message = await self.socket.receive()
                if message["type"] == "websocket.disconnect":
                    return
                await self._handle(message)
        except WebSocketDisconnect:
            pass
        finally:
            # Shielded: when the connection itself is cancelled, the feedback being written
            # must still be waited for, not left running with nobody watching it.
            with CancelScope(shield=True):
                await self._stop_captions()
                if warm_up:
                    warm_up.cancel()
                await asyncio.gather(*self.background)

    # --- connection ----------------------------------------------------------

    async def _open(self) -> bool:
        """The first message must carry a valid token, for one of the user's interviews."""
        try:
            async with asyncio.timeout(AUTH_TIMEOUT_SECONDS):
                message = await self.socket.receive()
            if message["type"] == "websocket.disconnect":
                return False
            hello = _parse(message.get("text") or "")
            token = hello.get("token")
            if hello.get("type") != "auth" or not isinstance(token, str):
                raise UnauthorizedError("Not authenticated.")
            self.user_id = await run_in_threadpool(self._authorize, token)
        except TimeoutError:
            await self.socket.close(CLOSE_UNAUTHORIZED)
            return False
        except DojoError as exc:
            await self._send_error(exc)
            await self.socket.close(
                CLOSE_NOT_FOUND if exc.status_code == 404 else CLOSE_UNAUTHORIZED
            )
            return False
        await self._send("ready")
        return True

    def _authorize(self, token: str) -> uuid.UUID:
        with self.sessions() as db:
            user_id = get_current_user(db, token).id
            InterviewService(db, self.engine).get(user_id, self.interview_id)  # or 404
            return user_id

    async def _warm_up(self) -> None:
        for model in (self.captioner, self.transcriber):
            try:
                await run_in_threadpool(model.load)
            except Exception:  # reported when the model is really needed
                logger.warning("Could not load %s", type(model).__name__, exc_info=True)

    # --- messages --------------------------------------------------------------

    async def _handle(self, message: dict[str, Any]) -> None:
        audio = message.get("bytes")
        if audio is not None:
            if self.take:  # frames still in flight after "stop" are ignored
                self.take.feed(audio)
            return
        try:
            data = _parse(message.get("text") or "")
            match data.get("type"):
                case "start":
                    await self._start()
                case "stop":
                    await self._stop()
                case "answer":
                    await self._answer(data)
                case _:
                    raise InvalidInputError("Unknown message type.")
        except DojoError as exc:
            await self._send_error(exc)
        except Exception:
            logger.exception("Live interview %s failed", self.interview_id)
            await self._send(
                "error", status=500, code="internal_error", message="Something went wrong."
            )

    async def _start(self) -> None:
        """A new take of the current answer: it replaces any earlier one."""
        await self._stop_captions()
        self.take = None
        language, question = await run_in_threadpool(self._current_question)
        self.take = CaptionStream(language, question, max_seconds=MAX_AUDIO_SECONDS)
        self.captions = asyncio.create_task(self._caption(self.take))

    def _current_question(self) -> tuple[str, str]:
        with self.sessions() as db:
            interview = InterviewService(db, self.engine).get(self.user_id, self.interview_id)
            question = InterviewRead.model_validate(interview).current_question
            if question is None:
                raise ConflictError("No question is waiting for an answer.")
            return interview.language, question.question

    async def _caption(self, take: CaptionStream) -> None:
        """Captions are a help, never a requirement: if they fail, the answer goes on."""
        read = 0
        shown = ""
        try:
            while True:
                if len(take.audio) - read < CAPTION_EVERY_SECONDS * BYTES_PER_SECOND:
                    await asyncio.sleep(0.1)
                    continue
                read = len(take.audio)
                text = await run_in_threadpool(take.update, self.captioner)
                if text and text != shown:
                    shown = text
                    await self._send("caption", text=text)
        except Exception:
            logger.warning("Live captions stopped", exc_info=True)

    async def _stop_captions(self) -> None:
        if self.captions:
            self.captions.cancel()
            with suppress(asyncio.CancelledError):
                await self.captions
            self.captions = None

    async def _stop(self) -> None:
        """The answer is over: transcribe all of it with the accurate model."""
        take, self.take = self.take, None
        await self._stop_captions()
        if take is None:
            raise ConflictError("No answer is being recorded.")
        result = await run_in_threadpool(self._transcribe, bytes(take.audio))
        await self._send("transcript", **result.model_dump(mode="json"))

    def _transcribe(self, pcm: bytes) -> TranscriptionRead:
        with self.sessions() as db:
            result = InterviewService(db, self.engine).transcribe(
                self.user_id,
                self.interview_id,
                pcm_to_wav(pcm) if pcm else b"",
                "audio/wav",
                self.transcriber,
                replace=True,
            )
            return TranscriptionRead.model_validate(result, from_attributes=True)

    async def _answer(self, data: dict[str, Any]) -> None:
        try:
            answer = AnswerSubmit.model_validate(data)
        except ValidationError as exc:
            raise InvalidInputError("Send a position and an answer.") from exc
        interview = await run_in_threadpool(self._submit, answer)
        await self._send("interview", interview=interview.model_dump(mode="json"))
        task = asyncio.create_task(
            run_in_threadpool(write_missing_feedback, self.sessions, self.engine, self.interview_id)
        )
        self.background.add(task)
        task.add_done_callback(self.background.discard)

    def _submit(self, answer: AnswerSubmit) -> InterviewRead:
        """Runs in a worker thread. If the client leaves meanwhile, the answer is still saved."""
        with self.sessions() as db:
            service = InterviewService(db, self.engine)
            practice = service.get(self.user_id, self.interview_id).mode == InterviewMode.PRACTICE

            def on_progress(stage: str, turn: Turn) -> None:
                event: dict[str, Any] = {"stage": stage}
                # Other modes hide scores and feedback until the end: don't leak them here.
                if practice and stage == "coach":
                    event["feedback"] = (turn.get("feedback") or {}).get("feedback")
                from_thread.run(self._send_event, "progress", event)

            return InterviewRead.model_validate(
                service.answer(self.user_id, self.interview_id, answer, on_progress=on_progress)
            )

    # --- sending -------------------------------------------------------------

    async def _send(self, kind: str, **data: Any) -> None:
        await self._send_event(kind, data)

    async def _send_event(self, kind: str, data: dict[str, Any]) -> None:
        async with self._sending:  # captions and replies come from different tasks
            # The client may be gone. Work in progress must still finish and be saved.
            with suppress(WebSocketDisconnect, RuntimeError):
                await self.socket.send_json({"type": kind, **data})

    async def _send_error(self, exc: DojoError) -> None:
        await self._send("error", status=exc.status_code, code=exc.code, message=exc.message)


def _parse(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise InvalidInputError("Send JSON messages.")
    return data
