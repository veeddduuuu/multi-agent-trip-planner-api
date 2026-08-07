"""India-focused recent news for travel safety (NewsAPI.org)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.config import get_settings

NEWS_EVERYTHING_URL = "https://newsapi.org/v2/everything"
NEWS_HEADLINES_URL = "https://newsapi.org/v2/top-headlines"

# Prefer Indian / South Asia English outlets when NewsAPI allows domain filter.
_INDIA_DOMAINS = ",".join(
    [
        "thehindu.com",
        "hindustantimes.com",
        "indianexpress.com",
        "timesofindia.indiatimes.com",
        "ndtv.com",
        "news18.com",
        "indiatoday.in",
        "theprint.in",
        "scroll.in",
    ]
)

_RISK_KEYWORDS = (
    "flood",
    "floods",
    "landslide",
    "landslides",
    "curfew",
    "protest",
    "protests",
    "strike",
    "bandh",
    "cyclone",
    "earthquake",
    "riot",
    "violence",
    "terror",
    "advisory",
    "evacuation",
    "heatwave",
    "heat wave",
    "cloudburst",
    "stampede",
)


@dataclass
class NewsHeadline:
    title: str
    source: str
    url: str = ""
    published_at: str = ""
    description: str = ""


@dataclass
class SafetyNewsResult:
    ok: bool
    configured: bool
    headlines: list[NewsHeadline] = field(default_factory=list)
    query: str = ""
    source: str = "newsapi"
    notes: list[str] = field(default_factory=list)
    raw_error: str | None = None

    def to_prompt_block(self) -> str:
        if not self.configured:
            return (
                "LIVE SAFETY NEWS TOOL: NEWS_API_KEY not configured. "
                "Give a cautious India-travel safety read from general knowledge, "
                "mark risk_level as unknown if unsure, and say news was not live-checked."
            )
        if not self.ok:
            return (
                "LIVE SAFETY NEWS TOOL: unavailable. "
                f"Reason: {self.raw_error or 'unknown'}. "
                "Mark risk_level unknown unless you have clear seasonal hazards."
            )
        lines = [
            "LIVE SAFETY NEWS TOOL (NewsAPI, India-focused):",
            f"Query: {self.query}",
            f"Headlines found: {len(self.headlines)}",
        ]
        for n in self.notes:
            lines.append(f"Note: {n}")
        if not self.headlines:
            lines.append(
                "No matching risk headlines in the lookback window — "
                "treat as no recent red flags from this feed (not a guarantee of safety)."
            )
        else:
            lines.append("Recent headlines:")
            for h in self.headlines[:12]:
                desc = f" — {h.description[:160]}" if h.description else ""
                lines.append(
                    f"- [{h.published_at[:10] or '?'}] {h.source}: {h.title}{desc}"
                )
                if h.url:
                    lines.append(f"  url: {h.url}")
        return "\n".join(lines)


# Help NewsAPI prefer the tourist place over namesakes (e.g. Manali refinery in TN).
_DESTINATION_CONTEXT: dict[str, str] = {
    "manali": "Himachal OR Kullu OR \"Himachal Pradesh\"",
    "goa": "Panaji OR Calangute OR Baga OR \"North Goa\" OR \"South Goa\"",
    "leh": "Ladakh OR Leh",
    "ladakh": "Leh OR Ladakh",
    "rishikesh": "Uttarakhand OR Ganga OR \"Rishikesh\"",
    "varanasi": "\"Uttar Pradesh\" OR Banaras OR Kashi",
    "shimla": "Himachal OR \"Shimla\"",
    "munnar": "Kerala OR Munnar",
    "andaman": "\"Port Blair\" OR Andaman",
    "port blair": "Andaman OR \"Port Blair\"",
}


def _build_query(destination: str) -> str:
    place = destination.strip()
    risks = " OR ".join(_RISK_KEYWORDS[:12])
    ctx = _DESTINATION_CONTEXT.get(place.lower())
    place_clause = f'("{place}" OR {place})'
    if ctx:
        place_clause = f'({place_clause} AND ({ctx}))'
    return f"{place_clause} AND (India OR Indian) AND ({risks})"


_IRRELEVANT = (
    "refinery",
    "bpd",
    "crude",
    "stock",
    "sensex",
    "ipl",
    "cricket",
    "wicket",
    "football",
    "share price",
)


def _is_relevant_headline(title: str, description: str = "") -> bool:
    text = f"{title} {description}".lower()
    return not any(bad in text for bad in _IRRELEVANT)


def _parse_articles(payload: dict[str, Any]) -> list[NewsHeadline]:
    out: list[NewsHeadline] = []
    for item in payload.get("articles") or []:
        title = (item.get("title") or "").strip()
        if not title or title.lower() == "[removed]":
            continue
        description = str(item.get("description") or "")
        if not _is_relevant_headline(title, description):
            continue
        source = ""
        src = item.get("source")
        if isinstance(src, dict):
            source = str(src.get("name") or "")
        elif src:
            source = str(src)
        out.append(
            NewsHeadline(
                title=title,
                source=source,
                url=str(item.get("url") or ""),
                published_at=str(item.get("publishedAt") or ""),
                description=description,
            )
        )
    return out


async def fetch_india_safety_news(
    destination: str,
    *,
    lookback_days: int = 14,
) -> SafetyNewsResult:
    """
    Fetch recent India-relevant risk headlines for a destination.

    Requires NEWS_API_KEY. Never raises — returns ok=False on failure.
    """
    settings = get_settings()
    api_key = (settings.news_api_key or "").strip()
    if not api_key:
        return SafetyNewsResult(
            ok=False,
            configured=False,
            raw_error="NEWS_API_KEY missing",
            notes=["Add NEWS_API_KEY from https://newsapi.org/register"],
        )

    query = _build_query(destination)
    since = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    params = {
        "q": query,
        "language": "en",
        "sortBy": "publishedAt",
        "pageSize": 15,
        "from": since.date().isoformat(),
        "domains": _INDIA_DOMAINS,
    }
    headers = {"X-Api-Key": api_key}

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(NEWS_EVERYTHING_URL, params=params, headers=headers)
            # Free developer keys sometimes reject domains filter — retry without it.
            if resp.status_code == 400:
                params.pop("domains", None)
                resp = await client.get(
                    NEWS_EVERYTHING_URL, params=params, headers=headers
                )
            if resp.status_code == 401:
                return SafetyNewsResult(
                    ok=False,
                    configured=True,
                    query=query,
                    raw_error="NewsAPI unauthorized — check NEWS_API_KEY",
                )
            resp.raise_for_status()
            data = resp.json()

        if data.get("status") == "error":
            return SafetyNewsResult(
                ok=False,
                configured=True,
                query=query,
                raw_error=str(data.get("message") or data),
            )

        headlines = _parse_articles(data)
        notes: list[str] = []
        if "domains" not in params:
            notes.append("Domain filter unavailable; results may include non-India outlets.")
        if not headlines:
            # Broader fallback: place + India (+ regional context when known)
            ctx = _DESTINATION_CONTEXT.get(destination.strip().lower(), "")
            broad_q = f"{destination} India"
            if ctx:
                broad_q = f"{destination} India ({ctx})"
            broad_params = {
                "q": broad_q,
                "language": "en",
                "sortBy": "publishedAt",
                "pageSize": 10,
                "from": since.date().isoformat(),
            }
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(
                    NEWS_EVERYTHING_URL, params=broad_params, headers=headers
                )
                resp.raise_for_status()
                broad = resp.json()
            headlines = _parse_articles(broad)
            notes.append(
                "No risk-keyword hits; fell back to broader destination headlines."
            )
            query = broad_q

        return SafetyNewsResult(
            ok=True,
            configured=True,
            headlines=headlines[:12],
            query=query,
            notes=notes,
        )
    except httpx.HTTPError as exc:
        return SafetyNewsResult(
            ok=False,
            configured=True,
            query=query,
            raw_error=f"http error: {exc}",
        )
    except Exception as exc:  # noqa: BLE001
        return SafetyNewsResult(
            ok=False,
            configured=True,
            query=query,
            raw_error=str(exc),
        )
