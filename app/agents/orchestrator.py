"""Orchestrator: runs agents in a planned order and builds the API response."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from app.agents.budget import BudgetAgent
from app.agents.critic import CriticAgent
from app.agents.hotels import HotelsAgent
from app.agents.itinerary import ItineraryAgent
from app.agents.travel import TravelAgent
from app.agents.weather import WeatherAgent
from app.config import get_settings
from app.llm.groq_client import get_groq
from app.memory.store import TripMemory
from app.models.schemas import TripPlanRequest, TripPlanResponse, TripMeta


class Orchestrator:
    """
    Pipeline:
      1) weather + travel in parallel (independent)
      2) hotels
      3) itinerary
      4) budget
      5) critic
      6) assemble response
    """

    def __init__(self) -> None:
        llm = get_groq()
        self.weather = WeatherAgent(llm)
        self.travel = TravelAgent(llm)
        self.hotels = HotelsAgent(llm)
        self.itinerary = ItineraryAgent(llm)
        self.budget = BudgetAgent(llm)
        self.critic = CriticAgent(llm)

    async def plan(self, request: TripPlanRequest) -> TripPlanResponse:
        memory = TripMemory(request=request)
        memory.note("orchestrator", "pipeline started")

        # Fan-out: independent agents can run together
        await asyncio.gather(
            self.weather.run(memory),
            self.travel.run(memory),
        )

        # Fan-in / sequential: each needs prior slots
        await self.hotels.run(memory)
        await self.itinerary.run(memory)
        await self.budget.run(memory)
        await self.critic.run(memory)

        memory.note("orchestrator", "pipeline finished")
        return self._to_response(memory)

    def _to_response(self, memory: TripMemory) -> TripPlanResponse:
        assert memory.weather and memory.travel and memory.hotels
        assert memory.itinerary and memory.budget and memory.critique

        summary_bits = [
            memory.weather.summary,
            memory.itinerary.summary,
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
