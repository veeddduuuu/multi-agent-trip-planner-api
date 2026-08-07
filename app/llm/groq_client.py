"""Thin async wrapper around Groq chat completions."""

from __future__ import annotations

import json
import re
from typing import Any, TypeVar

from groq import AsyncGroq
from pydantic import BaseModel

from app.config import get_settings

T = TypeVar("T", bound=BaseModel)

_JSON_BLOCK = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


def _extract_json(text: str) -> Any:
    """Parse JSON from raw model text (handles optional ```json fences)."""
    text = text.strip()
    match = _JSON_BLOCK.search(text)
    if match:
        text = match.group(1).strip()
    return json.loads(text)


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
        temperature: float = 0.4,
    ) -> T:
        """Ask the model for JSON and validate it into a Pydantic model."""
        messages = [
            {
                "role": "system",
                "content": (
                    f"{system}\n\n"
                    "Respond with ONLY valid JSON matching the required shape. "
                    "No markdown, no commentary."
                ),
            },
            {"role": "user", "content": user},
        ]
        completion = await self._client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            response_format={"type": "json_object"},
        )
        content = completion.choices[0].message.content or "{}"
        data = _extract_json(content)
        return schema.model_validate(data)


_client: GroqClient | None = None


def get_groq() -> GroqClient:
    global _client
    if _client is None:
        _client = GroqClient()
    return _client
