# FAQ / common doubts

## Is each agent a different model?

No. Same Groq model, different **system prompts** and **output schemas**. “Multi-agent” here means multi-role + shared memory + orchestration — not multi-model (you *can* assign cheaper/faster models per agent later).

## Why JSON instead of free text?

Frontends and downstream agents need stable fields. Pydantic rejects malformed shapes. Groq `response_format={"type":"json_object"}` helps the model stay on track.

## Why doesn’t weather use a real API yet?

It does now: `WeatherAgent` calls [Open-Meteo](https://open-meteo.com/) (geocode + forecast, no key). Dates beyond ~16 days fall back to seasonal norms.

## Is safety based on live news?

Yes when `NEWS_API_KEY` is set ([newsapi.org](https://newsapi.org/register)). The safety agent pulls India-focused risk headlines (floods, landslides, curfews, etc.) and scores `risk_level` / `safe_to_visit`. Without the key it still runs, but marks risk as unchecked/`unknown`.

## Are hotel/flight prices real?

No — planning estimates. Treat them as illustrative. Live booking needs partner APIs (Amadeus, etc.).

## Where is memory stored?

In a Python object for the duration of one request. When the response returns, it’s gone. That’s **working memory**, not a database.

## Why async?

LLM calls take seconds. `async` lets Uvicorn handle other requests meanwhile. `asyncio.gather` runs independent agents overlapping in time.

## What’s the difference between orchestrator and agents?

Agents = do one job. Orchestrator = decide **order**, concurrency, and **final assembly**. It doesn’t call Groq for “being the boss” in v1 — it’s plain Python control flow (clearer for learning).

## Can I call this from React / Flutter / anything?

Yes. It’s HTTP + JSON. Enable CORS (already on). Point `fetch`/Dio/httpx at `/api/v1/trips/plan`.

## Groq vs OpenAI API shape?

Very similar chat completions API. The `groq` Python SDK mirrors the OpenAI style (`chat.completions.create`). Skills transfer.

## Python 3.14 — will packages work?

Use a venv and recent FastAPI/Pydantic/Groq. If a wheel fails, try Python 3.12 in a separate venv — most tutorials pin 3.11–3.12.

## How do I debug an agent?

1. Log `memory.log`
2. Print the user prompt in `build_user_prompt`
3. Temporarily lower creativity (`temperature=0.2`)
4. Check `/docs` and the 502 `detail` string for parse errors

## Do I need Docker?

No. venv + uvicorn is enough for learning.
