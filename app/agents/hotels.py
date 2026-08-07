"""Hotels / lodging specialist agent."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.agents.budget_math import envelope_hint
from app.memory.store import TripMemory
from app.models.schemas import HotelsPlan


class HotelsAgent(BaseAgent[HotelsPlan]):
    name = "hotels"
    output_schema = HotelsPlan
    system_prompt = (
        "You are a lodging specialist. Recommend 2-4 stay options that FIT the "
        "strict hard budget cap. At least one option's total_estimate MUST fit "
        "the lodging envelope so the whole trip stays under budget. "
        "Prefer guesthouses/budget hotels when the cap is tight. "
        "total_estimate = price_per_night * nights for ALL travelers if price is "
        "per room; be explicit. Estimates only — not live booking. "
        "JSON keys: summary, recommendations[{name,area,type,nights,price_per_night,"
        "total_estimate,why,pros[],cons[]}]."
    )

    def build_user_prompt(self, memory: TripMemory) -> str:
        r = memory.request
        from datetime import date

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
                f"\nREVISION REQUIRED: previous total was {revise.get('total')} "
                f"{r.budget.currency}, over by {revise.get('over_by')}. "
                f"Pick MUCH cheaper stays. lodging envelope is strict.\n"
            )
        return (
            f"Find stays in {r.destination} ({r.start_date} to {r.end_date}).\n"
            f"{envelope_hint(r.budget.amount, r.budget.currency, nights, r.travelers)}\n"
            f"travelers={r.travelers}, stay_type={r.preferences.stay_type}\n"
            f"{extra}"
            f"Context:\n{self._context_json(memory)}"
        )

    def write_to_memory(self, memory: TripMemory, result: HotelsPlan) -> None:
        memory.hotels = result
