"""Weather specialist agent — Open-Meteo tool + LLM interpretation."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.memory.store import TripMemory
from app.models.schemas import WeatherDay, WeatherReport
from app.tools.weather_open_meteo import WeatherToolResult, get_weather_context


class WeatherAgent(BaseAgent[WeatherReport]):
    name = "weather"
    output_schema = WeatherReport
    system_prompt = (
        "You are a travel weather specialist for trips (especially India). "
        "You will be given LIVE Open-Meteo data when available. "
        "Prefer live numbers over invention. If mode is seasonal_fallback, "
        "say so clearly and use climate norms. "
        "Return practical alerts (monsoon, heatwave, cyclone, fog) and packing tips. "
        "Return a FLAT JSON object with EXACT top-level keys: "
        "summary (string), "
        "daily (array of {date,condition,high_c,low_c,precipitation_chance,notes}), "
        "alerts (string array), packing_tips (string array), "
        "source (string: open-meteo|seasonal|llm), resolved_place (string). "
        "Do NOT nest under weather_forecast or weather."
    )

    def __init__(self, llm=None) -> None:
        super().__init__(llm)
        self._tool: WeatherToolResult | None = None

    async def run(self, memory: TripMemory) -> WeatherReport:
        memory.note(self.name, "started")
        r = memory.request
        self._tool = await get_weather_context(r.destination, r.start_date, r.end_date)
        if self._tool.ok:
            memory.note(
                self.name,
                f"open-meteo {self._tool.mode}; days={len(self._tool.daily)}",
            )
        else:
            memory.note(self.name, f"open-meteo failed: {self._tool.raw_error}")

        user_prompt = self.build_user_prompt(memory)
        result = await self.llm.complete_json(
            system=self.system_prompt,
            user=user_prompt,
            schema=self.output_schema,
        )
        result = self._merge_tool_data(result)
        self.write_to_memory(memory, result)
        memory.mark_ran(self.name)
        memory.note(self.name, "finished")
        return result

    def build_user_prompt(self, memory: TripMemory) -> str:
        r = memory.request
        tool_block = (
            self._tool.to_prompt_block()
            if self._tool
            else "LIVE WEATHER TOOL: not run."
        )
        return (
            f"Plan weather outlook for {r.destination} "
            f"from {r.start_date} to {r.end_date}.\n"
            f"Travelers: {r.travelers}. Interests: {r.preferences.interests}.\n"
            f"{tool_block}\n"
            f"Full context:\n{self._context_json(memory)}"
        )

    def _merge_tool_data(self, result: WeatherReport) -> WeatherReport:
        """Prefer live daily rows when the tool returned them."""
        tool = self._tool
        if not tool or not tool.ok or not tool.place:
            if not result.source:
                result.source = "llm"
            return result

        place = tool.place
        resolved = ", ".join(
            x for x in (place.name, place.admin1, place.country) if x
        )
        result.resolved_place = result.resolved_place or resolved
        if tool.mode == "forecast" and tool.daily:
            result.source = "open-meteo"
            # If the model skipped/changed days, replace with tool rows + keep notes if lengths match
            model_notes = {d.date: d.notes for d in result.daily}
            result.daily = [
                WeatherDay(
                    date=d.date,
                    condition=d.condition,
                    high_c=d.high_c,
                    low_c=d.low_c,
                    precipitation_chance=d.precipitation_chance,
                    notes=model_notes.get(d.date, ""),
                )
                for d in tool.daily
            ]
        elif tool.mode == "seasonal_fallback":
            result.source = result.source or "seasonal"
        else:
            result.source = result.source or "open-meteo"
        return result

    def write_to_memory(self, memory: TripMemory, result: WeatherReport) -> None:
        memory.weather = result
