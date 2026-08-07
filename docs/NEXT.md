# What’s next (roadmap for learning)

Pick one item at a time. Each teaches a different multi-agent skill.

## Implemented ✅

- [x] FastAPI endpoint + CORS
- [x] 6 specialist agents + orchestrator
- [x] Shared blackboard memory (`TripMemory`)
- [x] Groq JSON structured outputs
- [x] Parallel fan-out (weather ∥ travel)
- [x] Learning docs

## High value next

### 1. Real weather tool (tools / function calling)
Call [Open-Meteo](https://open-meteo.com/) (free, no key) from `WeatherAgent`, then let the LLM interpret. Teaches **tool use** vs pure hallucination.

### 2. Critic revise loop
If `critique.overall_score < 7` or any `high` issue → send itinerary+budget back through itinerary/budget agents once. Teaches **reflection / evaluator-optimizer**.

### 3. Persist plans
Save `TripPlanResponse` to SQLite/Postgres by `trip_id`. Add `GET /api/v1/trips/{id}`. Teaches **long-term memory**.

### 4. Stream agent progress (SSE)
Emit events: `weather.done`, `hotels.done`… Frontend shows a live checklist. Teaches **UX for multi-agent latency**.

### 5. Auth + rate limits
API keys for integrating apps. Teaches shipping an actual embeddable product.

### 6. Swap orchestrator to LangGraph
Same agents, graph edges for control flow + checkpointing. Teaches industry tooling without rewriting prompts from scratch.

### 7. RAG over destination guides
Embed wiki/travel notes; itinerary agent retrieves. Teaches **retrieval memory**.

### 8. Evaluation harness
Fixed test trips → score JSON with a rubric model. Teaches **agent evals** (don’t fly blind).

## Stretch

- Live hotel/flight APIs (Amadeus, etc.) behind Travel/Hotels agents
- Multi-user conversation memory (“change day 3 to museums”)
- Human-in-the-loop approval before finalizing

## Suggested learning order

`Open-Meteo tool` → `revise loop` → `SSE` → `persist` → `LangGraph`
