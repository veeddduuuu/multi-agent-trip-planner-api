"""Shared trip memory (blackboard) that agents read/write during a plan run."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.models.schemas import (
    BudgetBreakdown,
    Critique,
    HotelsPlan,
    ItineraryPlan,
    TravelPlan,
    TripPlanRequest,
    WeatherReport,
)


@dataclass
class TripMemory:
    """
    In-memory blackboard for ONE trip-planning run.

    - `request` is the user input (immutable intent)
    - each agent writes its slot when done
    - `log` is an append-only trace (great for learning/debugging)
    - `scratch` is free-form notes agents can leave for each other
    """

    request: TripPlanRequest
    trip_id: str = field(default_factory=lambda: str(uuid4()))
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    weather: WeatherReport | None = None
    travel: TravelPlan | None = None
    hotels: HotelsPlan | None = None
    itinerary: ItineraryPlan | None = None
    budget: BudgetBreakdown | None = None
    critique: Critique | None = None

    log: list[str] = field(default_factory=list)
    scratch: dict[str, Any] = field(default_factory=dict)
    agents_run: list[str] = field(default_factory=list)

    def note(self, agent: str, message: str) -> None:
        self.log.append(f"[{agent}] {message}")

    def mark_ran(self, agent: str) -> None:
        if agent not in self.agents_run:
            self.agents_run.append(agent)

    def snapshot(self) -> dict[str, Any]:
        """Compact view of what exists so far — useful in prompts."""
        return {
            "request": self.request.model_dump(),
            "weather": self.weather.model_dump() if self.weather else None,
            "travel": self.travel.model_dump() if self.travel else None,
            "hotels": self.hotels.model_dump() if self.hotels else None,
            "itinerary": self.itinerary.model_dump() if self.itinerary else None,
            "budget": self.budget.model_dump() if self.budget else None,
            "critique": self.critique.model_dump() if self.critique else None,
            "scratch": self.scratch,
        }
