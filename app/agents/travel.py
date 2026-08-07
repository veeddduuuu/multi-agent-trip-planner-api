"""Travel / transport specialist agent."""

from __future__ import annotations

from datetime import date

from app.agents.base import BaseAgent
from app.agents.budget_math import envelope_hint
from app.memory.store import TripMemory
from app.models.schemas import TravelPlan


class TravelAgent(BaseAgent[TravelPlan]):
    name = "travel"
    output_schema = TravelPlan
    system_prompt = (
        "You are a travel logistics specialist. Suggest how to reach the "
        "destination and move around locally. Costs are planning estimates "
        "in the user's currency — not live ticket prices. "
        "STRICT RULE: the cheapest to_destination option MUST fit the travel "
        "envelope of the total budget. "
        "Include at least one affordable option (train/bus) when the budget is tight. "
        "List alternatives in to_destination but do NOT assume the traveler buys all of them. "
        "JSON keys: summary, to_destination[{mode,from,to,duration_hours,estimated_cost,notes}], "
        "local_transport (array of plain strings), tips (array of plain strings). "
        "Use 'from' and 'to' for place names. Do NOT nest objects inside local_transport or tips."
    )

    def build_user_prompt(self, memory: TripMemory) -> str:
        r = memory.request
        origin = r.origin or "traveler's home city (unspecified)"
        try:
            nights = max(
                (
                    date.fromisoformat(r.end_date) - date.fromisoformat(r.start_date)
                ).days,
                1,
            )
        except ValueError:
            nights = 3
        revise = memory.scratch.get("budget_revise")
        extra = ""
        if revise:
            extra = (
                f"\nREVISION REQUIRED: previous plan over by {revise.get('over_by')} "
                f"{r.budget.currency}. Prefer train/bus over flights if needed.\n"
            )
        return (
            f"Origin: {origin}\nDestination: {r.destination}\n"
            f"Dates: {r.start_date} → {r.end_date}\n"
            f"{envelope_hint(r.budget.amount, r.budget.currency, nights, r.travelers)}\n"
            f"Preferred mode: {r.preferences.transport_mode}\n"
            f"{extra}"
            f"Context:\n{self._context_json(memory)}"
        )

    def write_to_memory(self, memory: TripMemory, result: TravelPlan) -> None:
        memory.travel = result
