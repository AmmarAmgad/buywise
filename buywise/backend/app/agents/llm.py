"""The only place that talks to Gemini.

Handles the free-tier limits: identical requests come from a cache, a rate-limit error
is retried once after a delay, and the critic falls back to the main model.
"""

import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Protocol, TypeVar

from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from app import config

log = logging.getLogger("buywise.llm")
Output = TypeVar("Output", bound=BaseModel)


class LLMError(RuntimeError):
    """A failure we can explain to the user. The message never contains the key."""


class Reply(BaseModel):
    text: str
    model: str
    cached: bool = False


class LLM(Protocol):
    def generate(self, role: str, system: str, prompt: str, schema: type[BaseModel]) -> Reply: ...


class ResponseCache:
    """Stores replies by the full request, so any change in the data is a new request."""

    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS replies (key TEXT PRIMARY KEY, model TEXT, text TEXT)"
        )
        self._lock = threading.Lock()

    @staticmethod
    def key(role: str, system: str, prompt: str, schema: type[BaseModel]) -> str:
        parts = [role, *config.MODELS[role], system, prompt, json.dumps(schema.model_json_schema())]
        return hashlib.sha256("\0".join(parts).encode()).hexdigest()

    def get(self, key: str) -> Reply | None:
        with self._lock:
            row = self._db.execute(
                "SELECT text, model FROM replies WHERE key = ?", [key]
            ).fetchone()
        return Reply(text=row[0], model=row[1], cached=True) if row else None

    def put(self, key: str, reply: Reply) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO replies VALUES (?, ?, ?)", [key, reply.model, reply.text]
            )


def retry_delay(error: Exception) -> float:
    """The wait Google asks for, such as 'retryDelay': '17s', else 5 seconds."""
    match = re.search(r"retry(?:Delay\W+| in )(\d+(?:\.\d+)?)\s*s", str(error))
    return float(match[1]) + 1 if match else 5.0


class GeminiLLM:
    def __init__(self, cache: ResponseCache | None = None, client=None) -> None:
        self._cache = cache
        self._client = client
        self._busy_until: dict[str, float] = {}

    def _connect(self):
        if self._client is None:
            from google import genai
            from google.genai import types

            load_dotenv(config.ENV_FILE)
            key = os.environ.get("GEMINI_API_KEY")
            if not key:
                raise LLMError("The Gemini key is missing. Add GEMINI_API_KEY to the .env file.")
            options = types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1))
            self._client = genai.Client(api_key=key, http_options=options)
        return self._client

    def generate(self, role: str, system: str, prompt: str, schema: type[BaseModel]) -> Reply:
        key = ResponseCache.key(role, system, prompt, schema)
        if self._cache and (hit := self._cache.get(key)):
            return hit
        reply = self._call_with_fallback(role, system, prompt, schema)
        try:
            schema.model_validate_json(reply.text)
        except ValidationError:
            return reply  # The caller decides what to do. Never cache a bad reply.
        if self._cache:
            self._cache.put(key, reply)
        return reply

    def _call_with_fallback(self, role, system, prompt, schema) -> Reply:
        from google.genai import errors

        models = config.MODELS[role]
        for position, model in enumerate(models):
            has_fallback = position < len(models) - 1
            if has_fallback and time.monotonic() < self._busy_until.get(model, 0):
                continue
            for attempt in range(1 if has_fallback else 2):
                try:
                    return self._call(model, system, prompt, schema, has_fallback)
                except errors.APIError as error:
                    log.warning("%s: %s returned %s", role, model, error.code)
                    if error.code not in (429, 500, 503, 504):
                        raise LLMError(
                            f"Gemini refused the request (error {error.code}). "
                            "Check the key and the model names."
                        ) from None
                    limited = error.code == 429
                    delay = retry_delay(error)
                except LLMError:
                    raise
                except Exception as error:  # Connection problems and timeouts
                    log.warning("%s: %s failed: %s", role, model, type(error).__name__)
                    limited, delay = False, 2.0
                if has_fallback:
                    self._busy_until[model] = time.monotonic() + config.SKIP_BUSY_MODEL_SECONDS
                    break
                if attempt == 1 or delay > config.MAX_RETRY_WAIT_SECONDS:
                    break
                time.sleep(delay)
        if limited:
            raise LLMError(
                "The free Gemini limit has been reached. Wait a minute and try again. "
                "If it still fails, the daily limit is used up and resets tomorrow."
            )
        raise LLMError("Gemini could not be reached. Check the internet connection and try again.")

    def _call(
        self, model: str, system: str, prompt: str, schema: type[BaseModel], has_fallback: bool
    ) -> Reply:
        from google.genai import types

        seconds = config.FALLBACK_AFTER_SECONDS if has_fallback else config.LLM_TIMEOUT_SECONDS

        response = self._connect().models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system,
                temperature=0,
                response_mime_type="application/json",
                response_json_schema=schema.model_json_schema(),
                http_options=types.HttpOptions(timeout=seconds * 1000),
            ),
        )
        return Reply(text=response.text or "", model=model)


class RecordedLLM:
    """Replays saved replies in order, for tests that must not use the quota."""

    def __init__(self, replies: list[dict]) -> None:
        self._replies = list(replies)
        self.prompts: list[tuple[str, str]] = []

    def generate(self, role: str, system: str, prompt: str, schema: type[BaseModel]) -> Reply:
        self.prompts.append((role, prompt))
        if not self._replies or self._replies[0]["role"] != role:
            raise AssertionError(f"No recorded reply for the {role} agent")
        saved = self._replies.pop(0)
        text = saved["reply"] if isinstance(saved["reply"], str) else json.dumps(saved["reply"])
        return Reply(text=text, model=saved.get("model", "recorded"))


class RecordingLLM:
    """Passes requests on and keeps the replies, to create the recorded files."""

    def __init__(self, inner: LLM) -> None:
        self._inner = inner
        self.replies: list[dict] = []

    def generate(self, role: str, system: str, prompt: str, schema: type[BaseModel]) -> Reply:
        reply = self._inner.generate(role, system, prompt, schema)
        try:
            content = json.loads(reply.text)
        except ValueError:
            content = reply.text
        self.replies.append({"role": role, "model": reply.model, "reply": content})
        return reply


def ask(
    llm: LLM, role: str, system: str, prompt: str, schema: type[Output]
) -> tuple[Output, Reply]:
    """Get a reply that matches the schema. A malformed one is requested once more."""
    for attempt in range(2):
        reply = llm.generate(role, system, prompt, schema)
        try:
            return schema.model_validate_json(reply.text), reply
        except ValidationError as error:
            log.warning("%s: reply does not match its schema (%s)", role, error.error_count())
            if attempt == 0:
                prompt += "\n\nYour last reply did not match the required JSON schema. Follow it."
    raise LLMError(f"The {role} agent did not return a usable answer. Please try again.")
