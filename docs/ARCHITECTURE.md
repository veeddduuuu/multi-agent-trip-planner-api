# Architecture

## What is a “multi-agent” system here?

One LLM call can do many things, but quality drops when you ask for everything at once. We split work into **specialist agents** (same model, different roles/prompts) and an **orchestrator** that decides order and merges results.

```
Frontend
   │  POST /api/v1/trips/plan
   ▼
FastAPI route  ──►  Orchestrator
                       │
          ┌────────────┼────────────┐
          ▼            ▼            ▼
       Weather      Travel       Safety   (parallel)
       (+Open-Meteo)            (+NewsAPI)
          └────────────┬────────────┘
                       ▼
                    Hotels
                       ▼
                   Itinerary
                       ▼
                    Budget
                       │
            (if over → revise; then hard-cap enforce)
                       ▼
                    Critic
                       ▼
              TripPlanResponse JSON
```

Budget is a **hard constraint**: agent prompts get an envelope, over-cap drafts trigger revise passes, then `enforce_hard_cap` scales daily → lodging → travel costs so the deterministic rollup is always ≤ the user cap.

Weather and safety agents call **tools** first (Open-Meteo / NewsAPI), then ask the LLM to interpret the live payload.


## Roles

| Agent | Reads | Writes | Why it exists |
|-------|-------|--------|---------------|
| Weather | request | `memory.weather` | Outdoor/packing constraints |
| Travel | request | `memory.travel` | How to get there / local transit |
| Hotels | request + weather/travel | `memory.hotels` | Lodging near the trip |
| Itinerary | all above | `memory.itinerary` | Day-by-day plan |
| Budget | full draft | `memory.budget` | Cost reality check |
| Critic | everything | `memory.critique` | Finds conflicts & weak spots |
| Orchestrator | — | response | Scheduling + assembly |

## Patterns you’ll see

1. **Pipeline / chain** — later agents depend on earlier outputs.
2. **Fan-out / fan-in** — weather + travel run together (`asyncio.gather`), then we wait for both.
3. **Blackboard** — shared `TripMemory` object all agents read/write (see MEMORY.md).
4. **Structured outputs** — every agent must return JSON validated by a Pydantic model.

## Why not CrewAI / LangGraph yet?

Frameworks hide the loop. For learning, a **hand-rolled orchestrator** makes the control flow obvious. After you’re comfortable, migrate the same agents into LangGraph (graph edges) or CrewAI (role crews) — see NEXT.md.

## Data flow (one request)

1. Client sends `TripPlanRequest` (Pydantic validates dates, budget, etc.).
2. Route creates `Orchestrator` → `TripMemory(request=...)`.
3. Each agent: build prompt from memory → Groq chat → parse JSON → write slot.
4. Orchestrator builds `TripPlanResponse` and returns it.

Nothing is stored after the response (yet). That’s intentional for v1 simplicity.
