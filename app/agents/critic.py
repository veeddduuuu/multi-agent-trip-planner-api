"""Critic / reviewer agent — finds holes in the draft plan."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.memory.store import TripMemory
from app.models.schemas import Critique


class CriticAgent(BaseAgent[Critique]):
    name = "critic"
    output_schema = Critique
    system_prompt = (
        "You are a skeptical trip critic. Review the full draft for "
        "unrealistic timing, budget lies, weather clashes, missing buffers, "
        "weak lodging choices, and safety red flags. "
        "The user has a STRICT hard budget cap; "
        "the API enforces total ≤ budget, so flag unrealistic activity "
        "descriptions that no longer match scaled costs. "
        "If safety.risk_level is high or safe_to_visit is false, severity must "
        "be high for safety. Score 0-10. "
        "Be specific and constructive. "
        "JSON keys: overall_score, strengths[], issues[{severity,area,message,suggestion}], "
        "revised_priorities[]."
    )

    def build_user_prompt(self, memory: TripMemory) -> str:
        return (
            "Critique this trip plan. Flag real problems, not nitpicks.\n"
            f"{self._context_json(memory)}"
        )

    def write_to_memory(self, memory: TripMemory, result: Critique) -> None:
        memory.critique = result
