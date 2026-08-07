"""Open-Meteo forecast + India-first geocoding (Nominatim → Open-Meteo)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import httpx

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Open-Meteo forecast horizon is roughly two weeks.
_MAX_FORECAST_DAYS = 16

_HTTP_HEADERS = {
    "User-Agent": "trip-planner-api/0.1 (India trip planner; local/dev)",
}

# Common India tourist names Open-Meteo often mis-resolves.
_INDIA_ALIASES: dict[str, tuple[str, float, float, str]] = {
    # name_key -> (label, lat, lon, admin1)
    "manali": ("Manali", 32.2432, 77.1892, "Himachal Pradesh"),
    "goa": ("Goa", 15.2993, 74.1240, "Goa"),
    "north goa": ("North Goa", 15.5256, 73.7630, "Goa"),
    "south goa": ("South Goa", 15.1500, 74.0000, "Goa"),
    "leh": ("Leh", 34.1526, 77.5771, "Ladakh"),
    "ladakh": ("Ladakh", 34.1526, 77.5771, "Ladakh"),
    "rishikesh": ("Rishikesh", 30.0869, 78.2676, "Uttarakhand"),
    "varanasi": ("Varanasi", 25.3176, 82.9739, "Uttar Pradesh"),
    "andaman": ("Port Blair", 11.6234, 92.7265, "Andaman and Nicobar"),
    "port blair": ("Port Blair", 11.6234, 92.7265, "Andaman and Nicobar"),
}

_WMO: dict[int, str] = {
    0: "clear sky",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "fog",
    48: "depositing rime fog",
    51: "light drizzle",
    53: "moderate drizzle",
    55: "dense drizzle",
    61: "slight rain",
    63: "moderate rain",
    65: "heavy rain",
    66: "light freezing rain",
    67: "heavy freezing rain",
    71: "slight snow",
    73: "moderate snow",
    75: "heavy snow",
    77: "snow grains",
    80: "slight rain showers",
    81: "moderate rain showers",
    82: "violent rain showers",
    85: "slight snow showers",
    86: "heavy snow showers",
    95: "thunderstorm",
    96: "thunderstorm with slight hail",
    99: "thunderstorm with heavy hail",
}


@dataclass
class GeoPlace:
    name: str
    latitude: float
    longitude: float
    country: str = ""
    admin1: str = ""


@dataclass
class DailyForecast:
    date: str
    condition: str
    high_c: float
    low_c: float
    precipitation_chance: float
    weather_code: int = 0


@dataclass
class WeatherToolResult:
    ok: bool
    place: GeoPlace | None = None
    daily: list[DailyForecast] = field(default_factory=list)
    source: str = "open-meteo"
    mode: str = "forecast"  # forecast | seasonal_fallback | error
    notes: list[str] = field(default_factory=list)
    raw_error: str | None = None

    def to_prompt_block(self) -> str:
        """Compact text block for the weather agent prompt."""
        if not self.ok or not self.place:
            return (
                "LIVE WEATHER TOOL: unavailable. "
                f"Reason: {self.raw_error or 'unknown'}. "
                "Use seasonal climate norms and say estimates are not live."
            )
        p = self.place
        lines = [
            "LIVE WEATHER TOOL (Open-Meteo):",
            f"Resolved place: {p.name}, {p.admin1}, {p.country} "
            f"({p.latitude:.4f},{p.longitude:.4f})",
            f"Mode: {self.mode}",
        ]
        for n in self.notes:
            lines.append(f"Note: {n}")
        if self.daily:
            lines.append("Daily forecast:")
            for d in self.daily:
                lines.append(
                    f"- {d.date}: {d.condition}, high {d.high_c}C / low {d.low_c}C, "
                    f"precip chance {d.precipitation_chance:.0f}%"
                )
        else:
            lines.append("No daily rows — rely on seasonal norms for these dates.")
        return "\n".join(lines)


def wmo_condition(code: int) -> str:
    return _WMO.get(code, f"code {code}")


async def geocode(destination: str, *, country_hint: str = "India") -> GeoPlace | None:
    """
    Resolve a place name for India-first trip planning.

    Order: local alias → Nominatim (OSM) → Open-Meteo geocoding.
    """
    query = destination.strip()
    if not query:
        return None

    alias = _INDIA_ALIASES.get(query.lower())
    if alias:
        label, lat, lon, admin1 = alias
        return GeoPlace(
            name=label,
            latitude=lat,
            longitude=lon,
            country="India",
            admin1=admin1,
        )

    nominatim = await _geocode_nominatim(query)
    if nominatim:
        return nominatim

    return await _geocode_open_meteo(query, country_hint=country_hint)


async def _geocode_nominatim(query: str) -> GeoPlace | None:
    params = {
        "q": query if "india" in query.lower() else f"{query}, India",
        "format": "json",
        "limit": 5,
        "countrycodes": "in",
        "addressdetails": 1,
    }
    try:
        async with httpx.AsyncClient(timeout=20.0, headers=_HTTP_HEADERS) as client:
            resp = await client.get(NOMINATIM_URL, params=params)
            resp.raise_for_status()
            results = resp.json() or []
    except httpx.HTTPError:
        return None

    if not results:
        return None

    pick = results[0]
    addr = pick.get("address") if isinstance(pick.get("address"), dict) else {}
    admin1 = str(
        addr.get("state")
        or addr.get("region")
        or addr.get("state_district")
        or ""
    )
    name = str(
        addr.get("city")
        or addr.get("town")
        or addr.get("village")
        or addr.get("county")
        or pick.get("name")
        or query
    )
    return GeoPlace(
        name=name,
        latitude=float(pick["lat"]),
        longitude=float(pick["lon"]),
        country="India",
        admin1=admin1,
    )


async def _geocode_open_meteo(
    query: str, *, country_hint: str = "India"
) -> GeoPlace | None:
    params: dict[str, Any] = {
        "name": query,
        "count": 10,
        "language": "en",
        "format": "json",
        "countryCode": "IN",
    }
    async with httpx.AsyncClient(timeout=20.0, headers=_HTTP_HEADERS) as client:
        resp = await client.get(GEOCODE_URL, params=params)
        resp.raise_for_status()
        data = resp.json()

    results = data.get("results") or []
    if not results:
        params.pop("countryCode", None)
        async with httpx.AsyncClient(timeout=20.0, headers=_HTTP_HEADERS) as client:
            resp = await client.get(GEOCODE_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
        results = data.get("results") or []
        if not results and "india" not in query.lower():
            return await _geocode_open_meteo(
                f"{query}, India", country_hint=country_hint
            )
        if not results:
            return None

    hint = country_hint.lower()
    india = [
        r
        for r in results
        if str(r.get("country", "")).lower() == hint
        or str(r.get("country_code", "")).lower() == "in"
    ]
    pool = india or results

    def score(r: dict[str, Any]) -> tuple[int, int]:
        admin = str(r.get("admin1") or "").lower()
        tourist_boost = 1 if admin in {
            "himachal pradesh",
            "goa",
            "kerala",
            "rajasthan",
            "uttarakhand",
            "ladakh",
            "jammu and kashmir",
        } else 0
        return (tourist_boost, int(r.get("population") or 0))

    pool = sorted(pool, key=score, reverse=True)
    pick = pool[0]
    return GeoPlace(
        name=str(pick.get("name") or query),
        latitude=float(pick["latitude"]),
        longitude=float(pick["longitude"]),
        country=str(pick.get("country") or ""),
        admin1=str(pick.get("admin1") or ""),
    )


def _clamp_forecast_window(start: date, end: date) -> tuple[date, date, list[str], bool]:
    """
    Open-Meteo only forecasts ~16 days ahead from today.
    Returns (start, end, notes, can_forecast).
    """
    notes: list[str] = []
    today = date.today()
    latest = today + timedelta(days=_MAX_FORECAST_DAYS)
    if end < today:
        notes.append(
            f"Requested dates {start}→{end} are in the past; using seasonal fallback."
        )
        return start, end, notes, False
    if start > latest:
        notes.append(
            f"Requested start {start} is beyond the ~{_MAX_FORECAST_DAYS}-day forecast "
            "horizon; using seasonal fallback."
        )
        return start, end, notes, False

    clamped_start = max(start, today)
    clamped_end = min(end, latest)
    if clamped_start != start or clamped_end != end:
        notes.append(
            f"Clamped live forecast to {clamped_start}→{clamped_end} "
            f"(Open-Meteo horizon ~{_MAX_FORECAST_DAYS} days)."
        )
    return clamped_start, clamped_end, notes, True


async def fetch_daily_forecast(
    place: GeoPlace,
    start_date: str,
    end_date: str,
) -> WeatherToolResult:
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except ValueError as exc:
        return WeatherToolResult(ok=False, raw_error=f"bad dates: {exc}")

    if end < start:
        return WeatherToolResult(ok=False, raw_error="end_date before start_date")

    clamped_start, clamped_end, notes, can_forecast = _clamp_forecast_window(start, end)
    if not can_forecast:
        return WeatherToolResult(
            ok=True,
            place=place,
            daily=[],
            mode="seasonal_fallback",
            notes=notes,
        )

    params = {
        "latitude": place.latitude,
        "longitude": place.longitude,
        "daily": ",".join(
            [
                "weather_code",
                "temperature_2m_max",
                "temperature_2m_min",
                "precipitation_probability_max",
            ]
        ),
        "timezone": "auto",
        "start_date": clamped_start.isoformat(),
        "end_date": clamped_end.isoformat(),
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(FORECAST_URL, params=params)
        resp.raise_for_status()
        data = resp.json()

    daily_raw = data.get("daily") or {}
    times = daily_raw.get("time") or []
    codes = daily_raw.get("weather_code") or []
    highs = daily_raw.get("temperature_2m_max") or []
    lows = daily_raw.get("temperature_2m_min") or []
    precips = daily_raw.get("precipitation_probability_max") or []

    days: list[DailyForecast] = []
    for i, day in enumerate(times):
        code = int(codes[i]) if i < len(codes) and codes[i] is not None else 0
        days.append(
            DailyForecast(
                date=str(day),
                condition=wmo_condition(code),
                high_c=float(highs[i]) if i < len(highs) and highs[i] is not None else 0.0,
                low_c=float(lows[i]) if i < len(lows) and lows[i] is not None else 0.0,
                precipitation_chance=float(
                    precips[i] if i < len(precips) and precips[i] is not None else 0
                ),
                weather_code=code,
            )
        )

    mode = "forecast" if days else "seasonal_fallback"
    return WeatherToolResult(
        ok=True,
        place=place,
        daily=days,
        mode=mode,
        notes=notes,
    )


async def get_weather_context(destination: str, start_date: str, end_date: str) -> WeatherToolResult:
    """Geocode + forecast for agent prompts. Never raises — returns ok=False on failure."""
    try:
        place = await geocode(destination)
        if not place:
            return WeatherToolResult(
                ok=False,
                raw_error=f"could not geocode '{destination}'",
            )
        return await fetch_daily_forecast(place, start_date, end_date)
    except httpx.HTTPError as exc:
        return WeatherToolResult(ok=False, raw_error=f"http error: {exc}")
    except Exception as exc:  # noqa: BLE001 — tool must not crash the pipeline
        return WeatherToolResult(ok=False, raw_error=str(exc))
