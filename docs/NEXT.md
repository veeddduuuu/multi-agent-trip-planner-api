# What’s next (roadmap for learning)

Pick one item at a time. Each teaches a different multi-agent skill.

## Implemented ✅

- [x] FastAPI endpoint + CORS
- [x] 6 specialist agents + orchestrator
- [x] Shared blackboard memory (`TripMemory`)
- [x] Groq JSON structured outputs
- [x] Parallel fan-out (weather ∥ travel)
- [x] Learning docs
- [x] Hard budget envelope + deterministic budget rollup
- [x] Critic/budget revise loop (full + itinerary-only when over cap)
- [x] Deterministic hard-cap enforce (final total always ≤ budget)
- [x] Open-Meteo weather tool (geocode + forecast)
- [x] India safety agent + NewsAPI headlines tool

## High value next

### 1. Persist plans
Save `TripPlanResponse` to SQLite/Postgres by `trip_id`. Add `GET /api/v1/trips/{id}`. Teaches **long-term memory**.

### 2. Stream agent progress (SSE)
Emit events: `weather.done`, `hotels.done`… Frontend shows a live checklist. Teaches **UX for multi-agent latency**.

### 3. Auth + rate limits
API keys for integrating apps. Teaches shipping an actual embeddable product.

### 4. Swap orchestrator to LangGraph
Same agents, graph edges for control flow + checkpointing. Teaches industry tooling without rewriting prompts from scratch.

### 5. RAG over destination guides
Embed wiki/travel notes; itinerary agent retrieves. Teaches **retrieval memory**.

### 6. Evaluation harness
Fixed test trips → score JSON with a rubric model. Teaches **agent evals** (don’t fly blind).

## Stretch

- Live hotel/flight APIs (Amadeus, etc.) behind Travel/Hotels agents
- Indian Railways / bus fare tools
- Multi-user conversation memory (“change day 3 to museums”)
- Human-in-the-loop approval before finalizing

## Suggested learning order

`Amadeus hotels/flights` → `SSE` → `persist` → `LangGraph`
