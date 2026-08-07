"""Day-by-day itinerary specialist agent."""

from __future__ import annotations

from datetime import date

from app.agents.base import BaseAgent
from app.agents.budget_math import envelope_hint, remaining_daily_hint
from app.memory.store import TripMemory
from app.models.schemas import ItineraryPlan


class ItineraryAgent(BaseAgent[ItineraryPlan]):
    name = "itinerary"
    output_schema = ItineraryPlan
    system_prompt = (
        "You are an itinerary designer. Build a realistic day-by-day plan "
        "using weather, lodging area, and traveler interests. Match pace "
        "(relaxed/moderate/packed). Put outdoor stuff on better weather days. "
        "STRICT RULE: sum(estimated_cost) across all days MUST fit the remaining "
        "budget after lodging + travel. Skip expensive add-ons "
        "(golf, spa packages, private guides) unless they fit the remaining money. "
        "Respect safety concerns (avoid flooded zones, protest areas, landslide roads). "
        "estimated_cost = food + activities for that day for the whole group. "
        "JSON keys: summary, days[{date,theme,morning,afternoon,evening,meals[],"
        "estimated_cost,weather_note}]."
    )

    def build_user_prompt(self, memory: TripMemory) -> str:
        r = memory.request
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
                f"\nREVISION REQUIRED: cut daily spend. Previous total "
                f"{revise.get('total')} was over by {revise.get('over_by')} "
                f"{r.budget.currency}. Prefer free/cheap sights, local food. "
                f"Sum of daily estimated_cost must fit the remaining pool.\n"
            )
        return (
            f"Build itinerary for {r.destination} ({r.start_date} → {r.end_date}).\n"
            f"{envelope_hint(r.budget.amount, r.budget.currency, nights, r.travelers)}\n"
            f"{remaining_daily_hint(memory)}\n"
            f"Pace={r.preferences.pace}, interests={r.preferences.interests}\n"
            f"{extra}"
            f"Context:\n{self._context_json(memory)}"
        )

    def write_to_memory(self, memory: TripMemory, result: ItineraryPlan) -> None:
        memory.itinerary = result
