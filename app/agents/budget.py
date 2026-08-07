"""Budget analyst agent — suggestions from LLM, totals from deterministic math."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.agents.base import BaseAgent
from app.agents.budget_math import reconcile_budget
from app.memory.store import TripMemory
from app.models.schemas import BudgetBreakdown


class _BudgetAdvice(BaseModel):
    suggestions: list[str] = Field(default_factory=list)


class BudgetAgent(BaseAgent[_BudgetAdvice]):
    name = "budget"
    output_schema = _BudgetAdvice
    system_prompt = (
        "You are a trip budget coach. The numeric totals are computed separately "
        "and the hard cap is absolute (total must be ≤ budget). "
        "Given the plan and whether it is over/under the hard cap, return ONLY "
        "practical cut or keep suggestions as plain strings. "
        "JSON: {\"suggestions\": [\"...\"]}."
    )

    def build_user_prompt(self, memory: TripMemory) -> str:
        r = memory.request
        draft = reconcile_budget(memory)
        status = "OVER BUDGET" if not draft.within_budget else "within budget"
        return (
            f"STRICT hard cap: {r.budget.amount} {r.budget.currency} (must not exceed). "
            f"Current rollup total={draft.total} ({status}, variance={draft.variance}). "
            f"Breakdown: travel={draft.travel}, lodging={draft.lodging}, "
            f"food={draft.food}, activities={draft.activities}.\n"
            f"If over budget, suggest concrete cuts. If under, optional upgrades.\n"
            f"Context:\n{self._context_json(memory)}"
        )

    def write_to_memory(self, memory: TripMemory, result: _BudgetAdvice) -> None:
        memory.budget = reconcile_budget(memory, suggestions=result.suggestions)

    async def run(self, memory: TripMemory) -> BudgetBreakdown:
        """Override to return BudgetBreakdown while LLM only advises."""
        memory.note(self.name, "started")
        advice = await self.llm.complete_json(
            system=self.system_prompt,
            user=self.build_user_prompt(memory),
            schema=_BudgetAdvice,
            temperature=0.2,
        )
        self.write_to_memory(memory, advice)
        memory.mark_ran(self.name)
        memory.note(self.name, "finished")
        assert memory.budget is not None
        return memory.budget
