# Memory — what we implemented

## Idea: blackboard

Agents don’t call each other directly. They share a **blackboard** (`TripMemory`):

- write their own slot when done
- read whatever is already there when building prompts

This is a classic multi-agent pattern (also called shared state / scratchpad).

## What’s in `TripMemory` (`app/memory/store.py`)

| Field | Role |
|-------|------|
| `request` | User intent (destination, dates, budget…) |
| `weather` / `travel` / `hotels` / `itinerary` / `budget` / `critique` | Agent output slots |
| `log` | Append-only trace: `[weather] started` … |
| `scratch` | Free-form `dict` for notes between agents |
| `agents_run` | Ordered list of agent names that finished |
| `trip_id` | UUID for this run |

`snapshot()` dumps the filled slots as a dict — agents stuff that into the user prompt so the LLM sees prior work.

## Lifecycle

```
request arrives
   → new TripMemory (empty slots)
   → weather writes weather
   → travel writes travel
   → hotels reads both, writes hotels
   → …
   → response built from slots
   → memory object is discarded (GC)
```

**This is short-term / working memory for one plan.** It is not chat history across users, and not a database.

## Types of memory (learning map)

| Type | In this project? | Meaning |
|------|------------------|---------|
| Working / blackboard | ✅ yes | Shared state for one run |
| Conversation buffer | ❌ | Multi-turn chat with a user |
| Summary memory | ❌ | Compress old turns |
| Vector / RAG memory | ❌ | Embed past trips, retrieve similar |
| Persistent store | ❌ | Postgres/Redis save plans by `trip_id` |
| Episodic | ❌ | “What did critic say last time?” |

## Why this design helps learning

- You can `print(memory.log)` later and see the pipeline.
- Adding an agent = add a slot + write in `write_to_memory`.
- No hidden framework state — it’s a plain `@dataclass`.

## Gaps (intentional)

- Not thread-safe across requests sharing one object (we create a **new** memory per request — fine).
- Critic output is not fed back to rewrite itinerary (no revise loop yet).
- `scratch` exists but agents barely use it — good exercise: have budget leave `scratch["must_cut"]` for critic.
