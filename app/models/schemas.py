"""Pydantic request/response schemas (the API contract)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class BudgetInput(BaseModel):
    amount: float = Field(gt=0, description="Total trip budget")
    currency: str = Field(default="USD", min_length=1)


class Preferences(BaseModel):
    pace: Literal["relaxed", "moderate", "packed"] = "moderate"
    interests: list[str] = Field(default_factory=list)
    stay_type: Literal["hostel", "budget", "boutique", "luxury", "apartment"] | None = None
    transport_mode: Literal["any", "flight", "train", "car", "mixed"] = "any"


class TripPlanRequest(BaseModel):
    destination: str = Field(min_length=1)
    origin: str | None = None
    start_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    budget: BudgetInput
    travelers: int = Field(default=1, ge=1)
    preferences: Preferences = Field(default_factory=Preferences)


class WeatherDay(BaseModel):
    date: str
    condition: str
    high_c: float
    low_c: float
    precipitation_chance: float
    notes: str = ""


class WeatherReport(BaseModel):
    summary: str
    daily: list[WeatherDay] = Field(default_factory=list)
    alerts: list[str] = Field(default_factory=list)
    packing_tips: list[str] = Field(default_factory=list)


class TravelLeg(BaseModel):
    mode: str
    from_place: str = Field(alias="from")
    to_place: str = Field(alias="to")
    duration_hours: float
    estimated_cost: float
    notes: str = ""

    model_config = {"populate_by_name": True}


class TravelPlan(BaseModel):
    summary: str
    to_destination: list[TravelLeg] = Field(default_factory=list)
    local_transport: list[str] = Field(default_factory=list)
    tips: list[str] = Field(default_factory=list)


class HotelOption(BaseModel):
    name: str
    area: str
    type: str
    nights: int
    price_per_night: float
    total_estimate: float
    why: str
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)


class HotelsPlan(BaseModel):
    summary: str
    recommendations: list[HotelOption] = Field(default_factory=list)


class ItineraryDay(BaseModel):
    date: str
    theme: str
    morning: str
    afternoon: str
    evening: str
    meals: list[str] = Field(default_factory=list)
    estimated_cost: float = 0
    weather_note: str = ""


class ItineraryPlan(BaseModel):
    summary: str
    days: list[ItineraryDay] = Field(default_factory=list)


class BudgetBreakdown(BaseModel):
    travel: float = 0
    lodging: float = 0
    food: float = 0
    activities: float = 0
    misc: float = 0
    total: float = 0
    currency: str = "USD"
    within_budget: bool = True
    variance: float = 0
    suggestions: list[str] = Field(default_factory=list)


class CritiqueIssue(BaseModel):
    severity: Literal["low", "medium", "high"]
    area: str
    message: str
    suggestion: str


class Critique(BaseModel):
    overall_score: float = Field(ge=0, le=10)
    strengths: list[str] = Field(default_factory=list)
    issues: list[CritiqueIssue] = Field(default_factory=list)
    revised_priorities: list[str] = Field(default_factory=list)


class TripMeta(BaseModel):
    model: str
    agents: list[str]
    generated_at: str


class TripPlanResponse(BaseModel):
    trip_id: str
    destination: str
    start_date: str
    end_date: str
    summary: str
    weather: WeatherReport
    travel: TravelPlan
    hotels: HotelsPlan
    itinerary: ItineraryPlan
    budget: BudgetBreakdown
    critique: Critique
    meta: TripMeta
