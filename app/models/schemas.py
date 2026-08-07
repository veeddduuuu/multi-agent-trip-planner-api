"""Pydantic request/response schemas (the API contract)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


def _coerce_str_list(value: Any) -> list[str]:
    """LLMs often return objects instead of plain strings — normalize."""
    if value is None:
        return []
    if not isinstance(value, list):
        return [str(value)]
    out: list[str] = []
    for item in value:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict):
            for key in ("text", "tip", "note", "summary", "message", "description"):
                if key in item and item[key]:
                    out.append(str(item[key]))
                    break
            else:
                # e.g. {"mode": "metro", "from": "...", "to": "..."}
                mode = item.get("mode")
                if mode and ("from" in item or "to" in item):
                    out.append(
                        f"{mode}: {item.get('from', '?')} → {item.get('to', '?')}"
                        + (f" ({item['notes']})" if item.get("notes") else "")
                    )
                else:
                    out.append(json_fallback(item))
        else:
            out.append(str(item))
    return out


def json_fallback(item: dict) -> str:
    import json

    return json.dumps(item, ensure_ascii=False)


def _unwrap_named_payload(
    data: Any,
    *keys: str,
    keep_if_present: tuple[str, ...] = ("summary",),
) -> Any:
    """8B models often nest under itinerary / hotels / travel / etc."""
    if not isinstance(data, dict):
        return data
    if any(k in data for k in keep_if_present):
        return data
    for key in keys:
        nested = data.get(key)
        if isinstance(nested, dict):
            merged = dict(nested)
            for k, v in data.items():
                if k == key:
                    continue
                if k not in merged:
                    merged[k] = v
            return merged
    return data


def _unwrap_weather_payload(data: Any) -> Any:
    """8B models often nest under weather_forecast / weather / forecast."""
    if not isinstance(data, dict):
        return data
    if "summary" in data:
        if "packing_tips" not in data:
            for alt in ("packing", "tips", "packingTips", "what_to_pack"):
                if alt in data:
                    data = {**data, "packing_tips": data[alt]}
                    break
        return data

    data = _unwrap_named_payload(
        data, "weather_forecast", "weather", "forecast", "report", "data", "outlook"
    )
    if not isinstance(data, dict):
        return data

    if "packing_tips" not in data:
        for alt in ("packing", "tips", "packingTips", "what_to_pack"):
            if alt in data:
                data = {**data, "packing_tips": data[alt]}
                break
    if "summary" not in data:
        data = {
            **data,
            "summary": (
                data.get("overview")
                or data.get("description")
                or data.get("condition")
                or "Seasonal outlook"
            ),
        }
    return data


def _coerce_weather_day(item: Any) -> dict[str, Any]:
    if not isinstance(item, dict):
        return {
            "date": "",
            "condition": str(item),
            "high_c": 0,
            "low_c": 0,
            "precipitation_chance": 0,
            "notes": "",
        }
    return {
        "date": str(item.get("date") or item.get("day") or ""),
        "condition": str(
            item.get("condition") or item.get("weather") or item.get("summary") or "varied"
        ),
        "high_c": float(item.get("high_c") or item.get("high") or item.get("max_c") or 0),
        "low_c": float(item.get("low_c") or item.get("low") or item.get("min_c") or 0),
        "precipitation_chance": float(
            item.get("precipitation_chance")
            or item.get("rain_chance")
            or item.get("precip")
            or 0
        ),
        "notes": str(item.get("notes") or item.get("note") or ""),
    }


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
    date: str = ""
    condition: str = "varied"
    high_c: float = 0
    low_c: float = 0
    precipitation_chance: float = 0
    notes: str = ""


class WeatherReport(BaseModel):
    summary: str
    daily: list[WeatherDay] = Field(default_factory=list)
    alerts: list[str] = Field(default_factory=list)
    packing_tips: list[str] = Field(default_factory=list)
    source: str = "llm"
    resolved_place: str = ""

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        data = _unwrap_weather_payload(data)
        if isinstance(data, dict) and "daily" in data and isinstance(data["daily"], list):
            data = {**data, "daily": [_coerce_weather_day(d) for d in data["daily"]]}
        return data

    @field_validator("alerts", "packing_tips", mode="before")
    @classmethod
    def _str_lists(cls, v: Any) -> list[str]:
        return _coerce_str_list(v)


class SafetyHeadline(BaseModel):
    title: str
    source: str = ""
    url: str = ""
    published_at: str = ""


class SafetyReport(BaseModel):
    summary: str
    risk_level: Literal["low", "moderate", "high", "unknown"] = "unknown"
    safe_to_visit: bool = True
    concerns: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    headlines: list[SafetyHeadline] = Field(default_factory=list)
    sources_note: str = ""

    @field_validator("concerns", "recommendations", mode="before")
    @classmethod
    def _str_lists(cls, v: Any) -> list[str]:
        return _coerce_str_list(v)

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        # LLMs sometimes nest under safety / safety_report
        for key in ("safety", "safety_report", "report"):
            nested = data.get(key)
            if isinstance(nested, dict) and ("summary" in nested or "risk_level" in nested):
                merged = {**nested}
                for k, v in data.items():
                    if k != key and k not in merged:
                        merged[k] = v
                data = merged
                break
        level = str(data.get("risk_level", "unknown")).lower().strip()
        aliases = {
            "ok": "low",
            "safe": "low",
            "medium": "moderate",
            "med": "moderate",
            "caution": "moderate",
            "dangerous": "high",
            "unsafe": "high",
            "critical": "high",
        }
        data = {**data, "risk_level": aliases.get(level, level if level in {"low", "moderate", "high", "unknown"} else "unknown")}
        if "safe_to_visit" not in data:
            data["safe_to_visit"] = data["risk_level"] in {"low", "moderate", "unknown"}
        return data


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

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        return _unwrap_named_payload(data, "travel", "travel_plan", "transport")

    @field_validator("local_transport", "tips", mode="before")
    @classmethod
    def _str_lists(cls, v: Any) -> list[str]:
        return _coerce_str_list(v)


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

    @field_validator("pros", "cons", mode="before")
    @classmethod
    def _str_lists(cls, v: Any) -> list[str]:
        return _coerce_str_list(v)


class HotelsPlan(BaseModel):
    summary: str
    recommendations: list[HotelOption] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        return _unwrap_named_payload(data, "hotels", "lodging", "stays", "accommodation")


class ItineraryDay(BaseModel):
    date: str
    theme: str
    morning: str
    afternoon: str
    evening: str
    meals: list[str] = Field(default_factory=list)
    estimated_cost: float = 0
    weather_note: str = ""

    @field_validator("meals", mode="before")
    @classmethod
    def _str_lists(cls, v: Any) -> list[str]:
        return _coerce_str_list(v)

    @field_validator("morning", "afternoon", "evening", "theme", "weather_note", mode="before")
    @classmethod
    def _as_str(cls, v: Any) -> str:
        if isinstance(v, dict):
            return _coerce_str_list([v])[0]
        return "" if v is None else str(v)


class ItineraryPlan(BaseModel):
    summary: str
    days: list[ItineraryDay] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data: Any) -> Any:
        return _unwrap_named_payload(data, "itinerary", "plan", "schedule", "days_plan")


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

    @field_validator("suggestions", mode="before")
    @classmethod
    def _str_lists(cls, v: Any) -> list[str]:
        return _coerce_str_list(v)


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

    @field_validator("strengths", "revised_priorities", mode="before")
    @classmethod
    def _str_lists(cls, v: Any) -> list[str]:
        return _coerce_str_list(v)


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
    safety: SafetyReport
    travel: TravelPlan
    hotels: HotelsPlan
    itinerary: ItineraryPlan
    budget: BudgetBreakdown
    critique: Critique
    meta: TripMeta
