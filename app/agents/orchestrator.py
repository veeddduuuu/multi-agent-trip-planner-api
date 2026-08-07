"""Orchestrator: runs agents in a planned order and builds the API response."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from app.agents.budget import BudgetAgent
from app.agents.budget_math import enforce_hard_cap, reconcile_budget
from app.agents.critic import CriticAgent
from app.agents.hotels import HotelsAgent
from app.agents.itinerary import ItineraryAgent
from app.agents.safety import SafetyAgent
from app.agents.travel import TravelAgent
from app.agents.weather import WeatherAgent
from app.config import get_settings
from app.llm.groq_client import get_groq
from app.memory.store import TripMemory
from app.models.schemas import TripMeta, TripPlanRequest, TripPlanResponse


class Orchestrator:
    """
    Pipeline:
      1) weather + travel + safety in parallel
      2) hotels → itinerary → budget
      3) if over budget → full revise pass (travel/hotels/itinerary/budget)
      4) if still over → itinerary-only cut pass
      5) deterministic hard-cap enforce (guarantees total ≤ budget)
      6) critic
      7) assemble response
    """

    def __init__(self) -> None:
        llm = get_groq()
        self.weather = WeatherAgent(llm)
        self.safety = SafetyAgent(llm)
        self.travel = TravelAgent(llm)
        self.hotels = HotelsAgent(llm)
        self.itinerary = ItineraryAgent(llm)
        self.budget = BudgetAgent(llm)
        self.critic = CriticAgent(llm)

    async def plan(self, request: TripPlanRequest) -> TripPlanResponse:
        memory = TripMemory(request=request)
        memory.note("orchestrator", "pipeline started")

        await asyncio.gather(
            self.weather.run(memory),
            self.travel.run(memory),
            self.safety.run(memory),
        )

        await self.hotels.run(memory)
        await self.itinerary.run(memory)
        await self.budget.run(memory)

        # Evaluator-optimizer: revise if over the hard cap
        if memory.budget and not memory.budget.within_budget:
            over = memory.budget.variance
            memory.scratch["budget_revise"] = {
                "total": memory.budget.total,
                "over_by": over,
                "pass": "full",
            }
            memory.note(
                "orchestrator",
                f"over budget by {over}; running full revise pass",
            )
            await self.travel.run(memory)
            await self.hotels.run(memory)
            await self.itinerary.run(memory)
            await self.budget.run(memory)

        # Second, cheaper pass: only cut daily spend against remaining pool
        if memory.budget and not memory.budget.within_budget:
            over = memory.budget.variance
            memory.scratch["budget_revise"] = {
                "total": memory.budget.total,
                "over_by": over,
                "pass": "itinerary",
            }
            memory.note(
                "orchestrator",
                f"still over by {over}; itinerary-only cut pass",
            )
            await self.itinerary.run(memory)
            await self.budget.run(memory)

        # Absolute guarantee: scale plan numbers so rollup ≤ hard cap
        cut_notes = enforce_hard_cap(memory)
        if cut_notes:
            memory.note("orchestrator", "hard-cap enforce: " + "; ".join(cut_notes))
        prior = memory.budget.suggestions if memory.budget else []
        memory.budget = reconcile_budget(
            memory,
            suggestions=[*prior, *cut_notes],
        )
        assert memory.budget.within_budget, "hard-cap enforce must leave plan under budget"

        await self.critic.run(memory)

        memory.note("orchestrator", "pipeline finished")
        return self._to_response(memory)

    def _to_response(self, memory: TripMemory) -> TripPlanResponse:
        assert memory.weather and memory.safety and memory.travel and memory.hotels
        assert memory.itinerary and memory.budget and memory.critique

        summary_bits = [
            memory.weather.summary,
            memory.safety.summary,
            memory.itinerary.summary,
            f"Safety: {memory.safety.risk_level} (safe_to_visit={memory.safety.safe_to_visit}).",
            f"Budget ok: {memory.budget.within_budget}.",
            f"Critic score: {memory.critique.overall_score}/10.",
        ]
        return TripPlanResponse(
            trip_id=memory.trip_id,
            destination=memory.request.destination,
            start_date=memory.request.start_date,
            end_date=memory.request.end_date,
            summary=" ".join(summary_bits),
            weather=memory.weather,
            safety=memory.safety,
            travel=memory.travel,
            hotels=memory.hotels,
            itinerary=memory.itinerary,
            budget=memory.budget,
            critique=memory.critique,
            meta=TripMeta(
                model=get_settings().groq_model,
                agents=memory.agents_run,
                generated_at=datetime.now(timezone.utc).isoformat(),
            ),
        )
