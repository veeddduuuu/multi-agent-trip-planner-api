"""Safety specialist — India news tool + LLM risk assessment."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.memory.store import TripMemory
from app.models.schemas import SafetyHeadline, SafetyReport
from app.tools.safety_india_news import SafetyNewsResult, fetch_india_safety_news


class SafetyAgent(BaseAgent[SafetyReport]):
    name = "safety"
    output_schema = SafetyReport
    system_prompt = (
        "You are a travel safety analyst focused on India destinations. "
        "You will receive LIVE NewsAPI headlines when available. "
        "Assess whether it is reasonably safe to visit for a normal tourist trip. "
        "Be balanced: political noise ≠ travel ban; floods/landslides/curfews matter. "
        "risk_level must be one of: low, moderate, high, unknown. "
        "safe_to_visit=false only when risk_level is high or conditions clearly unsafe. "
        "Include concrete concerns and practical recommendations. "
        "JSON keys: summary, risk_level, safe_to_visit, concerns[], recommendations[], "
        "headlines[{title,source,url,published_at}], sources_note."
    )

    def __init__(self, llm=None) -> None:
        super().__init__(llm)
        self._tool: SafetyNewsResult | None = None

    async def run(self, memory: TripMemory) -> SafetyReport:
        memory.note(self.name, "started")
        r = memory.request
        self._tool = await fetch_india_safety_news(r.destination)
        if self._tool.ok:
            memory.note(
                self.name,
                f"newsapi headlines={len(self._tool.headlines)}",
            )
        else:
            memory.note(
                self.name,
                f"newsapi skipped/failed: {self._tool.raw_error}",
            )

        result = await self.llm.complete_json(
            system=self.system_prompt,
            user=self.build_user_prompt(memory),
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
            else "LIVE SAFETY NEWS TOOL: not run."
        )
        weather_bit = ""
        if memory.weather:
            weather_bit = (
                f"Weather summary: {memory.weather.summary}. "
                f"Alerts: {memory.weather.alerts[:3]}.\n"
            )
        return (
            f"Assess travel safety for {r.destination}, India "
            f"({r.start_date} → {r.end_date}), travelers={r.travelers}.\n"
            f"{weather_bit}"
            f"{tool_block}\n"
            f"Context:\n{self._context_json(memory)}"
        )

    def _merge_tool_data(self, result: SafetyReport) -> SafetyReport:
        tool = self._tool
        if tool and tool.ok and tool.headlines and not result.headlines:
            result.headlines = [
                SafetyHeadline(
                    title=h.title,
                    source=h.source,
                    url=h.url,
                    published_at=h.published_at,
                )
                for h in tool.headlines[:8]
            ]
        if tool and not tool.configured:
            result.sources_note = (
                result.sources_note
                or "NewsAPI not configured — assessment is model knowledge only."
            )
            if result.risk_level == "low":
                result.risk_level = "unknown"
        elif tool and tool.ok:
            result.sources_note = (
                result.sources_note
                or "Headlines from NewsAPI (India-focused query); not an official advisory."
            )
        elif tool and not tool.ok:
            result.sources_note = (
                result.sources_note
                or f"Live news unavailable ({tool.raw_error}); treat as unchecked."
            )
            if result.risk_level == "low":
                result.risk_level = "unknown"
        return result

    def write_to_memory(self, memory: TripMemory, result: SafetyReport) -> None:
        memory.safety = result
