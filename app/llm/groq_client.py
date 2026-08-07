"""Thin async wrapper around Groq chat completions."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, TypeVar

from groq import APIStatusError, AsyncGroq, BadRequestError, RateLimitError
from pydantic import BaseModel, ValidationError

from app.config import get_settings

T = TypeVar("T", bound=BaseModel)

_JSON_BLOCK = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


class GroqRateLimited(RuntimeError):
    """Raised when Groq TPD/TPM/RPM is exhausted (after short retries)."""

    def __init__(self, message: str, *, retry_after_s: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_s = retry_after_s


def _extract_json(text: str) -> Any:
    """Parse JSON from raw model text (handles optional ```json fences)."""
    text = text.strip()
    match = _JSON_BLOCK.search(text)
    if match:
        text = match.group(1).strip()
    return json.loads(text)


def _retry_after_seconds(err: Exception) -> float | None:
    """Best-effort parse of Groq's retry hint."""
    headers = getattr(err, "response", None)
    if headers is not None:
        raw = getattr(headers, "headers", {}).get("retry-after")
        if raw:
            try:
                return float(raw)
            except ValueError:
                pass
    msg = str(err)
    m = re.search(r"try again in ([\d.]+)s", msg, re.I)
    if m:
        return float(m.group(1))
    return None


class GroqClient:
    """One shared client for all agents."""

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.groq_api_key:
            raise RuntimeError(
                "GROQ_API_KEY is missing. Copy .env.example to .env and add your key."
            )
        self.model = settings.groq_model
        self._client = AsyncGroq(api_key=settings.groq_api_key)

    async def complete_json(
        self,
        *,
        system: str,
        user: str,
        schema: type[T],
        temperature: float = 0.3,
        retries: int = 1,
    ) -> T:
        """Ask the model for JSON and validate it into a Pydantic model."""
        messages: list[dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    f"{system}\n\n"
                    "Respond with ONLY valid JSON matching the required shape. "
                    "Use double quotes for all keys/strings. Arrays must be JSON arrays. "
                    "No markdown, no commentary. Keep strings concise."
                ),
            },
            {"role": "user", "content": user},
        ]

        last_err: Exception | None = None
        for attempt in range(retries + 1):
            try:
                return await self._create_validated(
                    messages,
                    schema,
                    temperature=temperature if attempt == 0 else 0.1,
                )
            except (BadRequestError, json.JSONDecodeError, ValidationError, ValueError) as err:
                last_err = err
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Your previous reply was invalid JSON or failed schema validation. "
                            f"Error: {err}. Reply again with ONLY valid JSON."
                        ),
                    }
                )
            except GroqRateLimited:
                raise

        assert last_err is not None
        raise last_err

    async def _create_validated(
        self,
        messages: list[dict[str, str]],
        schema: type[T],
        *,
        temperature: float,
    ) -> T:
        # Short waits only (TPM/RPM). Daily TPD waits are minutes/hours — fail fast.
        for rate_try in range(3):
            try:
                completion = await self._client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=temperature,
                    response_format={"type": "json_object"},
                    max_tokens=2048,
                )
                content = completion.choices[0].message.content or "{}"
                data = _extract_json(content)
                return schema.model_validate(data)
            except RateLimitError as err:
                wait = _retry_after_seconds(err) or 5.0
                if wait > 90 or rate_try == 2:
                    raise GroqRateLimited(
                        f"Groq rate limit on `{self.model}`. {err}",
                        retry_after_s=wait,
                    ) from err
                await asyncio.sleep(min(wait + 0.5, 30))
            except APIStatusError as err:
                if err.status_code == 429:
                    wait = _retry_after_seconds(err) or 5.0
                    raise GroqRateLimited(
                        f"Groq rate limit on `{self.model}`. {err}",
                        retry_after_s=wait,
                    ) from err
                raise


_client: GroqClient | None = None


def get_groq() -> GroqClient:
    global _client
    if _client is None:
        _client = GroqClient()
    return _client


def reset_groq() -> None:
    """Drop cached client (e.g. after model change in tests)."""
    global _client
    _client = None
