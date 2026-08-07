"""Base agent interface — every specialist inherits this."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Generic, TypeVar

from pydantic import BaseModel

from app.llm.groq_client import GroqClient, get_groq
from app.memory.store import TripMemory

T = TypeVar("T", bound=BaseModel)


class BaseAgent(ABC, Generic[T]):
    """
    An agent = role prompt + read memory + call LLM + write memory.

    Subclasses set `name`, `system_prompt`, `output_schema`, and implement
    `build_user_prompt` + `write_to_memory`.
    """

    name: str
    system_prompt: str
    output_schema: type[T]

    def __init__(self, llm: GroqClient | None = None) -> None:
        self.llm = llm or get_groq()

    @abstractmethod
    def build_user_prompt(self, memory: TripMemory) -> str:
        ...

    @abstractmethod
    def write_to_memory(self, memory: TripMemory, result: T) -> None:
        ...

    async def run(self, memory: TripMemory) -> T:
        memory.note(self.name, "started")
        user_prompt = self.build_user_prompt(memory)
        result = await self.llm.complete_json(
            system=self.system_prompt,
            user=user_prompt,
            schema=self.output_schema,
        )
        self.write_to_memory(memory, result)
        memory.mark_ran(self.name)
        memory.note(self.name, "finished")
        return result

    def _context_json(self, memory: TripMemory) -> str:
        """Serialize current memory for the model."""
        return json.dumps(memory.snapshot(), indent=2, default=str)
