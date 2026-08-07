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
    SafetyReport,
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
    safety: SafetyReport | None = None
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

    def snapshot(self, *, compact: bool = True) -> dict[str, Any]:
        """View of filled slots for prompts. compact=True keeps token use down."""
        req = self.request.model_dump()
        out: dict[str, Any] = {
            "request": req,
            "scratch": self.scratch or None,
        }
        if self.weather:
            w = self.weather
            out["weather"] = {
                "summary": w.summary,
                "source": w.source,
                "resolved_place": w.resolved_place,
                "alerts": w.alerts[:3],
                "packing_tips": w.packing_tips[:3],
                "daily": [
                    {
                        "date": d.date,
                        "condition": d.condition,
                        "high_c": d.high_c,
                        "low_c": d.low_c,
                    }
                    for d in (w.daily[:7] if compact else w.daily)
                ],
            }
        if self.safety:
            s = self.safety
            out["safety"] = {
                "summary": s.summary,
                "risk_level": s.risk_level,
                "safe_to_visit": s.safe_to_visit,
                "concerns": s.concerns[:5],
                "recommendations": s.recommendations[:5],
                "headlines": [
                    {"title": h.title, "source": h.source, "published_at": h.published_at}
                    for h in s.headlines[:5]
                ],
            }
        if self.travel:
            t = self.travel
            out["travel"] = {
                "summary": t.summary,
                "to_destination": [
                    {
                        "mode": leg.mode,
                        "from": leg.from_place,
                        "to": leg.to_place,
                        "estimated_cost": leg.estimated_cost,
                    }
                    for leg in t.to_destination[:4]
                ],
                "tips": t.tips[:3],
            }
        if self.hotels:
            out["hotels"] = {
                "summary": self.hotels.summary,
                "recommendations": [
                    {
                        "name": h.name,
                        "area": h.area,
                        "type": h.type,
                        "nights": h.nights,
                        "price_per_night": h.price_per_night,
                        "total_estimate": h.total_estimate,
                    }
                    for h in self.hotels.recommendations[:3]
                ],
            }
        if self.itinerary:
            out["itinerary"] = {
                "summary": self.itinerary.summary,
                "days": [
                    {
                        "date": d.date,
                        "theme": d.theme,
                        "estimated_cost": d.estimated_cost,
                        "morning": d.morning[:120],
                        "afternoon": d.afternoon[:120],
                        "evening": d.evening[:120],
                    }
                    for d in self.itinerary.days
                ],
            }
        if self.budget:
            out["budget"] = self.budget.model_dump()
        return out
