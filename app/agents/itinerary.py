"""Day-by-day itinerary specialist agent."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.memory.store import TripMemory
from app.models.schemas import ItineraryPlan


class ItineraryAgent(BaseAgent[ItineraryPlan]):
    name = "itinerary"
    output_schema = ItineraryPlan
    system_prompt = (
        "You are an itinerary designer. Build a realistic day-by-day plan "
        "using weather, lodging area, and traveler interests. Match pace "
        "(relaxed/moderate/packed). Put outdoor stuff on better weather days. "
        "JSON keys: summary, days[{date,theme,morning,afternoon,evening,meals[],"
        "estimated_cost,weather_note}]."
    )

    def build_user_prompt(self, memory: TripMemory) -> str:
        r = memory.request
        return (
            f"Build itinerary for {r.destination} ({r.start_date} → {r.end_date}).\n"
            f"Pace={r.preferences.pace}, interests={r.preferences.interests}\n"
            f"Context:\n{self._context_json(memory)}"
        )

    def write_to_memory(self, memory: TripMemory, result: ItineraryPlan) -> None:
        memory.itinerary = result
