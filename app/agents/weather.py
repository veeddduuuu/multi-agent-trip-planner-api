"""Weather specialist agent."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.memory.store import TripMemory
from app.models.schemas import WeatherReport


class WeatherAgent(BaseAgent[WeatherReport]):
    name = "weather"
    output_schema = WeatherReport
    system_prompt = (
        "You are a travel weather specialist. Given destination and dates, "
        "estimate typical conditions, daily outlook, alerts (storms, heat, "
        "monsoon, wildfire smoke, etc.), and packing tips. Be practical. "
        "If dates are far out, say so and use seasonal climate norms. "
        "JSON keys: summary, daily[{date,condition,high_c,low_c,precipitation_chance,notes}], "
        "alerts[], packing_tips[]."
    )

    def build_user_prompt(self, memory: TripMemory) -> str:
        r = memory.request
        return (
            f"Plan weather outlook for {r.destination} "
            f"from {r.start_date} to {r.end_date}.\n"
            f"Travelers: {r.travelers}. Interests: {r.preferences.interests}.\n"
            f"Full context:\n{self._context_json(memory)}"
        )

    def write_to_memory(self, memory: TripMemory, result: WeatherReport) -> None:
        memory.weather = result
