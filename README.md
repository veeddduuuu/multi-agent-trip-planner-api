# Trip Planner API

Multi-agent REST API that turns trip constraints into a structured plan: weather, travel, lodging, day-by-day itinerary, budget breakdown, and a critique pass.

Built with **FastAPI**, **Pydantic**, and **Groq** (Llama). Specialist agents share a per-request blackboard; an orchestrator runs them in a fixed pipeline with one parallel fan-out.

---

## Problem statement

Planning a trip spans several domains that fight each other: weather affects outdoor days, lodging depends on area and transport, itinerary cost must fit a budget, and preferences (pace, interests) cut across all of it.

A single LLM prompt that asks for “everything” tends to produce inconsistent plans — hotels that ignore weather, days that blow the budget, or travel legs that don’t match the stay.

This API addresses that by:

1. **Splitting work by role** — weather, travel, hotels, itinerary, budget, critic each own one concern.
2. **Ordering dependencies** — later agents read earlier outputs from shared memory.
3. **Returning a typed contract** — every section is validated JSON the frontend can render without scraping prose.

Estimates are model-generated planning aids, not live booking or weather APIs (see [Limitations](#limitations)).

---

## Features

- `POST /api/v1/trips/plan` — full structured trip plan in one call
- Six specialist agents + safety + orchestrator (hand-rolled, no CrewAI/LangGraph)
- Parallel weather ∥ travel ∥ safety, then sequential hotels → itinerary → budget → critic
- Live Open-Meteo weather + optional NewsAPI India safety headlines
- Strict hard budget: revise loop + deterministic cost scaling so `budget.total ≤ budget.amount`
- Shared in-request blackboard (`TripMemory`)
- Pydantic request/response validation
- CORS configurable for any frontend
- OpenAPI docs at `/docs`

---

## Architecture

```mermaid
flowchart TB
    Client["Client / Frontend"]
    API["FastAPI<br/>POST /api/v1/trips/plan"]
    Orch["Orchestrator"]
    Mem[("TripMemory<br/>blackboard")]

    Client -->|TripPlanRequest| API
    API --> Orch
    Orch <--> Mem

    subgraph parallel ["Phase 1 — parallel"]
        W[WeatherAgent + Open-Meteo]
        T[TravelAgent]
        S[SafetyAgent + NewsAPI]
    end

    subgraph sequential ["Phase 2 — sequential"]
        H[HotelsAgent]
        I[ItineraryAgent]
        B[BudgetAgent]
        C[CriticAgent]
    end

    Orch --> parallel
    parallel --> sequential
    sequential --> Orch
    Orch -->|TripPlanResponse| API
    API --> Client
```

### Pipeline

| Step | Agents | Mode | Depends on |
|------|--------|------|------------|
| 1 | Weather, Travel, Safety | `asyncio.gather` | Request (+ Open-Meteo / NewsAPI tools) |
| 2 | Hotels | Sequential | Weather, travel, safety |
| 3 | Itinerary | Sequential | Hotels + above |
| 4 | Budget | Sequential | Full draft |
| 5 | Revise (if over) | Full then itinerary-only | Budget variance |
| 6 | Hard-cap enforce | Deterministic scale | Always |
| 7 | Critic | Sequential | Under-budget draft |
| 8 | Assemble | — | All slots filled |

### Component layout

```mermaid
flowchart LR
    subgraph app
        routes[api/routes.py]
        orch[agents/orchestrator.py]
        agents[agents/*]
        mem[memory/store.py]
        schemas[models/schemas.py]
        groq[llm/groq_client.py]
    end

    routes --> orch
    orch --> agents
    agents --> mem
    agents --> groq
    routes --> schemas
    orch --> schemas
```

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/MEMORY.md](docs/MEMORY.md).

---

## Tech stack

| Layer | Choice |
|-------|--------|
| API | FastAPI, Uvicorn |
| Validation | Pydantic v2 |
| Config | pydantic-settings, `.env` |
| LLM | Groq (`llama-3.3-70b-versatile` by default) |
| Concurrency | `asyncio` (fan-out / fan-in) |

---

## Getting started

### Prerequisites

- Python 3.11+
- A [Groq API key](https://console.groq.com/keys)

### Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# set GROQ_API_KEY=...
```

### Run with Docker

```bash
docker compose up --build
```

API on **http://127.0.0.1:8080** (host port override: `HOST_PORT=8000 docker compose up --build`).

### Run locally (venv)

```bash
uvicorn app.main:app --reload --port 8000
```

| Endpoint | URL (Docker) | URL (local) |
|----------|--------------|-------------|
| Health | http://127.0.0.1:8080/health | http://127.0.0.1:8000/health |
| Swagger | http://127.0.0.1:8080/docs | http://127.0.0.1:8000/docs |
| Plan trip | `POST` http://127.0.0.1:8080/api/v1/trips/plan | same path on :8000 |

### Environment

| Variable | Default | Description |
|----------|---------|-------------|
| `GROQ_API_KEY` | _(empty)_ | Required for planning |
| `GROQ_MODEL` | `llama-3.1-8b-instant` | Groq model id |
| `NEWS_API_KEY` | _(empty)_ | Optional; India safety headlines via NewsAPI |
| `HOST` | `0.0.0.0` | Bind host |
| `PORT` | `8000` | Bind port |
| `CORS_ORIGIN` | `*` | `*` or comma-separated origins |

---

## API

### `GET /health`

```json
{
  "status": "ok",
  "groq_configured": true,
  "model": "llama-3.3-70b-versatile"
}
```

### `POST /api/v1/trips/plan`

**Request**

```bash
curl -s http://127.0.0.1:8000/api/v1/trips/plan \
  -H 'Content-Type: application/json' \
  -d '{
    "destination": "Lisbon",
    "origin": "London",
    "start_date": "2026-09-10",
    "end_date": "2026-09-17",
    "budget": { "amount": 1500, "currency": "USD" },
    "travelers": 2,
    "preferences": {
      "pace": "moderate",
      "interests": ["food", "museums"],
      "stay_type": "boutique",
      "transport_mode": "any"
    }
  }'
```

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `destination` | string | yes | |
| `origin` | string | no | Home / departure city |
| `start_date` / `end_date` | `YYYY-MM-DD` | yes | |
| `budget.amount` | number `> 0` | yes | |
| `budget.currency` | string | no | Default `USD` |
| `travelers` | int `≥ 1` | no | Default `1` |
| `preferences.pace` | `relaxed` \| `moderate` \| `packed` | no | |
| `preferences.interests` | string[] | no | |
| `preferences.stay_type` | hostel / budget / boutique / luxury / apartment | no | |
| `preferences.transport_mode` | any / flight / train / car / mixed | no | |

**Response** (shape)

```json
{
  "trip_id": "uuid",
  "destination": "Lisbon",
  "start_date": "2026-09-10",
  "end_date": "2026-09-17",
  "summary": "...",
  "weather": {
    "summary": "...",
    "daily": [],
    "alerts": [],
    "packing_tips": [],
    "source": "open-meteo",
    "resolved_place": "..."
  },
  "safety": {
    "summary": "...",
    "risk_level": "low",
    "safe_to_visit": true,
    "concerns": [],
    "recommendations": [],
    "headlines": [],
    "sources_note": "..."
  },
  "travel": { "summary": "...", "to_destination": [], "local_transport": [], "tips": [] },
  "hotels": { "summary": "...", "recommendations": [] },
  "itinerary": { "summary": "...", "days": [] },
  "budget": {
    "travel": 0, "lodging": 0, "food": 0, "activities": 0, "misc": 0,
    "total": 0, "currency": "USD", "within_budget": true, "variance": 0, "suggestions": []
  },
  "critique": {
    "overall_score": 0,
    "strengths": [],
    "issues": [],
    "revised_priorities": []
  },
  "meta": { "model": "...", "agents": [], "generated_at": "..." }
}
```

Errors: `503` if `GROQ_API_KEY` is missing; `502` if the LLM or JSON parse fails.

Full schemas: `app/models/schemas.py`.

---

## Project structure

```
app/
  main.py                 # FastAPI app, CORS
  config.py               # Settings from env
  api/routes.py           # /health, /api/v1/trips/plan
  models/schemas.py       # Request / response contracts
  llm/groq_client.py      # Groq JSON helper
  memory/store.py         # TripMemory blackboard
  agents/
    base.py               # Shared agent base
    orchestrator.py       # Pipeline + response assembly
    weather.py            # + Open-Meteo tool
    safety.py             # + NewsAPI India headlines
    travel.py
    hotels.py
    itinerary.py
    budget.py
    budget_math.py
    critic.py
  tools/
    weather_open_meteo.py
    safety_india_news.py
docs/                     # Design notes, roadmap, FAQ
```

---

## Limitations

- Weather uses **Open-Meteo** when dates are within ~16 days; farther dates use seasonal norms.
- Safety uses **NewsAPI** when `NEWS_API_KEY` is set; without it, risk is marked unchecked.
- Hotels and flights are still **LLM estimates**, not live booking APIs.
- Memory is **per request** (process RAM); plans are not persisted.
- Budget totals are enforced numerically; activity *descriptions* may still sound pricier than the scaled costs.
- Critic reviews once after budget enforcement; it does not rewrite the itinerary.
- Latency is multi-agent (several sequential Groq calls after the first parallel group).

Roadmap and next steps: [docs/NEXT.md](docs/NEXT.md).

---

## Further reading

| Doc | Contents |
|-----|----------|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Agents, patterns, request lifecycle |
| [docs/MEMORY.md](docs/MEMORY.md) | Blackboard design |
| [docs/LIBRARIES.md](docs/LIBRARIES.md) | FastAPI, Pydantic, Groq, asyncio |
| [docs/PYTHON_NOTES.md](docs/PYTHON_NOTES.md) | Language features used in the repo |
| [docs/FAQ.md](docs/FAQ.md) | Common questions |
| [docs/NEXT.md](docs/NEXT.md) | Suggested improvements |

---
