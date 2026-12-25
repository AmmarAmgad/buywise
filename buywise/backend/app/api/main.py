"""The web API. It also serves the built interface."""

import logging
import queue
import threading
from collections.abc import Callable, Iterator
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from app.agents.llm import LLM, GeminiLLM, ResponseCache
from app.api.sessions import Session, SessionStore
from app.config import CHROMA_DIR, DB_PATH, FRONTEND_DIR, LLM_CACHE_PATH
from app.data.build import connect, ensure_built
from app.graph.result import Answer, Step
from app.graph.workflow import Workflow
from app.models import Laptop, Rule, UserProfile
from app.tools.documents import open_store, search_documents
from app.tools.products import load_laptops

log = logging.getLogger("buywise.api")

BUSY = "Wait for the current answer to finish."
UNEXPECTED = "Something went wrong while preparing the answer. Please try again."


class Message(BaseModel):
    text: str = Field(max_length=1000)

    @field_validator("text")
    @classmethod
    def not_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Write a message first")
        return value.strip()


ShortText = Annotated[str, Field(min_length=1, max_length=100)]


class ProfileInput(UserProfile):
    """Needs from the form. The text goes into prompts, so its size is limited."""

    uses: list[ShortText] = Field(default=[], max_length=10)
    must_haves: list[Rule] = Field(default=[], max_length=15)
    avoid: list[ShortText] = Field(default=[], max_length=10)


class SessionInfo(BaseModel):
    session_id: str
    laptops: int
    prices_checked: str


class AnswerEvent(BaseModel):
    type: str = "answer"
    answer: Answer


class StepEvent(BaseModel):
    type: str = "step"
    step: Step


def stream(session: Session, work: Callable[[Callable[[Step], None]], Answer]) -> Iterator[str]:
    """Run the workflow in a thread and yield one JSON line per step, then the answer."""
    events: queue.Queue[BaseModel | None] = queue.Queue()

    def run() -> None:
        try:
            answer = work(lambda step: events.put(StepEvent(step=step)))
        except Exception:
            log.exception("The workflow failed")
            answer = Answer(kind="error", text=UNEXPECTED, profile=session.profile)
        finally:
            session.busy.release()
        events.put(AnswerEvent(answer=answer))
        events.put(None)

    threading.Thread(target=run, daemon=True).start()
    while (event := events.get()) is not None:
        yield event.model_dump_json() + "\n"


def create_app(llm: LLM | None = None, today: date | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        ensure_built()
        app.state.store = open_store(CHROMA_DIR)
        app.state.llm = llm or GeminiLLM(ResponseCache(LLM_CACHE_PATH))
        app.state.sessions = SessionStore()
        connection = connect(DB_PATH)
        # Load the search model now, so the first question is not slower than the rest.
        search_documents(connection, app.state.store, "memory", limit=1)
        connection.close()
        yield

    app = FastAPI(title="BuyWise", lifespan=lifespan)

    def find_session(session_id: str) -> Session:
        session = app.state.sessions.get(session_id)
        if session is None:
            raise HTTPException(404, "This session has ended. Reload the page to start again.")
        return session

    def respond(session: Session, work: Callable[[Workflow], Answer]) -> StreamingResponse:
        if not session.busy.acquire(blocking=False):
            raise HTTPException(409, BUSY)

        def job(on_step: Callable[[Step], None]) -> Answer:
            connection = connect(DB_PATH)
            try:
                workflow = Workflow(connection, app.state.store, app.state.llm, today, on_step)
                return work(workflow)
            finally:
                connection.close()

        return StreamingResponse(stream(session, job), media_type="application/x-ndjson")

    @app.post("/api/sessions", status_code=201)
    def start_session() -> SessionInfo:
        connection = connect(DB_PATH)
        count = connection.execute("SELECT count(*) FROM variants").fetchone()[0]
        checked = connection.execute("SELECT min(checked) FROM offers").fetchone()[0]
        connection.close()
        session = app.state.sessions.create()
        return SessionInfo(session_id=session.session_id, laptops=count, prices_checked=checked)

    @app.post("/api/sessions/{session_id}/messages")
    def send_message(session_id: str, message: Message) -> StreamingResponse:
        session = find_session(session_id)

        def work(workflow: Workflow) -> Answer:
            answer = workflow.answer(
                message.text, list(session.history), session.profile, session.recommended
            )
            session.remember(message.text, answer)
            return answer

        return respond(session, work)

    @app.put("/api/sessions/{session_id}/profile")
    def save_profile(session_id: str, profile: ProfileInput) -> UserProfile:
        session = find_session(session_id)
        if session.busy.locked():
            raise HTTPException(409, BUSY)
        session.profile = UserProfile(**profile.model_dump())
        return session.profile

    @app.post("/api/sessions/{session_id}/recommendation")
    def recommend(session_id: str) -> StreamingResponse:
        session = find_session(session_id)

        def work(workflow: Workflow) -> Answer:
            answer = workflow.recommend(session.profile)
            session.remember("Recommend a laptop for the needs I chose.", answer)
            return answer

        return respond(session, work)

    @app.get("/api/products/{variant_id}")
    def get_product(variant_id: str) -> Laptop:
        connection = connect(DB_PATH)
        laptops = load_laptops(connection, today or date.today())
        connection.close()
        for laptop in laptops:
            if laptop.variant_id == variant_id:
                return laptop
        raise HTTPException(404, "There is no such laptop in our sources.")

    @app.middleware("http")
    async def no_cache_for_api(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    if FRONTEND_DIR.exists():
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="interface")
    return app
