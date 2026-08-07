"""Hotels / lodging specialist agent."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.memory.store import TripMemory
from app.models.schemas import HotelsPlan


class HotelsAgent(BaseAgent[HotelsPlan]):
    name = "hotels"
    output_schema = HotelsPlan
    system_prompt = (
        "You are a lodging specialist. Recommend 2-4 stay options that fit "
        "budget and trip vibe. Prefer areas near planned activities when "
        "itinerary/travel context exists. Estimates only — not live booking. "
        "JSON keys: summary, recommendations[{name,area,type,nights,price_per_night,"
        "total_estimate,why,pros[],cons[]}]."
    )

    def build_user_prompt(self, memory: TripMemory) -> str:
        r = memory.request
        return (
            f"Find stays in {r.destination} ({r.start_date} to {r.end_date}).\n"
            f"Budget total: {r.budget.amount} {r.budget.currency}, "
            f"travelers={r.travelers}, stay_type={r.preferences.stay_type}\n"
            f"Context (use weather/travel if present):\n{self._context_json(memory)}"
        )

    def write_to_memory(self, memory: TripMemory, result: HotelsPlan) -> None:
        memory.hotels = result
