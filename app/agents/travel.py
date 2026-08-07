"""Travel / transport specialist agent."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.memory.store import TripMemory
from app.models.schemas import TravelPlan


class TravelAgent(BaseAgent[TravelPlan]):
    name = "travel"
    output_schema = TravelPlan
    system_prompt = (
        "You are a travel logistics specialist. Suggest how to reach the "
        "destination and move around locally. Costs are planning estimates "
        "in the user's currency — not live ticket prices. "
        "JSON keys: summary, to_destination[{mode,from,to,duration_hours,estimated_cost,notes}], "
        "local_transport (array of plain strings), tips (array of plain strings). "
        "Use 'from' and 'to' for place names. Do NOT nest objects inside local_transport or tips."
    )

    def build_user_prompt(self, memory: TripMemory) -> str:
        r = memory.request
        origin = r.origin or "traveler's home city (unspecified)"
        return (
            f"Origin: {origin}\nDestination: {r.destination}\n"
            f"Dates: {r.start_date} → {r.end_date}\n"
            f"Budget: {r.budget.amount} {r.budget.currency}, travelers={r.travelers}\n"
            f"Preferred mode: {r.preferences.transport_mode}\n"
            f"Context:\n{self._context_json(memory)}"
        )

    def write_to_memory(self, memory: TripMemory, result: TravelPlan) -> None:
        memory.travel = result
