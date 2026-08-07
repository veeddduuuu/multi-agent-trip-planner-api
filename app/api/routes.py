"""HTTP routes."""

from fastapi import APIRouter, HTTPException

from app.agents.orchestrator import Orchestrator
from app.config import get_settings
from app.models.schemas import TripPlanRequest, TripPlanResponse

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "groq_configured": bool(settings.groq_api_key),
        "model": settings.groq_model,
    }


@router.post("/api/v1/trips/plan", response_model=TripPlanResponse)
async def plan_trip(body: TripPlanRequest) -> TripPlanResponse:
    """Run the multi-agent pipeline and return a structured trip plan."""
    settings = get_settings()
    if not settings.groq_api_key:
        raise HTTPException(
            status_code=503,
            detail="GROQ_API_KEY not configured. See .env.example",
        )
    try:
        orchestrator = Orchestrator()
        return await orchestrator.plan(body)
    except Exception as exc:  # noqa: BLE001 — surface LLM/parse errors cleanly
        raise HTTPException(status_code=502, detail=str(exc)) from exc
