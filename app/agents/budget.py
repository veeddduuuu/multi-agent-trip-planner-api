"""Budget analyst agent."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.memory.store import TripMemory
from app.models.schemas import BudgetBreakdown


class BudgetAgent(BaseAgent[BudgetBreakdown]):
    name = "budget"
    output_schema = BudgetBreakdown
    system_prompt = (
        "You are a trip budget analyst. Roll up travel, lodging, food, "
        "activities, and misc from the draft plan. Compare to the user's "
        "total budget. Suggest cuts or upgrades. "
        "JSON keys: travel, lodging, food, activities, misc, total, currency, "
        "within_budget, variance (total - budget; negative means under), suggestions[]."
    )

    def build_user_prompt(self, memory: TripMemory) -> str:
        r = memory.request
        return (
            f"User budget cap: {r.budget.amount} {r.budget.currency} "
            f"for {r.travelers} traveler(s).\n"
            f"Roll up costs from this plan context:\n{self._context_json(memory)}"
        )

    def write_to_memory(self, memory: TripMemory, result: BudgetBreakdown) -> None:
        memory.budget = result
