# Libraries we use

## FastAPI

Web framework for APIs. You declare routes as Python functions; it validates bodies with Pydantic and generates OpenAPI docs at `/docs`.

```python
@router.post("/api/v1/trips/plan")
async def plan_trip(body: TripPlanRequest) -> TripPlanResponse:
    ...
```

- `async def` = can await LLM calls without blocking the whole server.
- Run with **Uvicorn** (ASGI server): `uvicorn app.main:app --reload`

Docs: https://fastapi.tiangolo.com

## Pydantic v2

Data validation + settings. `BaseModel` parses JSON → typed objects; bad input → 422 automatically via FastAPI.

```python
class TripPlanRequest(BaseModel):
    destination: str
    start_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
```

`pydantic-settings` loads `.env` into `Settings` (`app/config.py`).

Docs: https://docs.pydantic.dev

## Groq SDK (`groq`)

Talks to Groq’s OpenAI-compatible Chat Completions API (fast open models).

```python
from groq import AsyncGroq
client = AsyncGroq(api_key=...)
completion = await client.chat.completions.create(
    model="llama-3.3-70b-versatile",
    messages=[...],
    response_format={"type": "json_object"},
)
```

We wrap this in `app/llm/groq_client.py` so agents only call `complete_json(...)`.

- Sync client: `Groq` · Async: `AsyncGroq` (we use async)
- Key: https://console.groq.com/keys
- Chat docs: https://console.groq.com/docs/text-chat

## python-dotenv / pydantic-settings

Load `GROQ_API_KEY` from `.env` so secrets stay out of git.

## httpx

HTTP client used under the hood by the Groq SDK. You may use it later for Open-Meteo weather, etc.

## asyncio (stdlib)

`asyncio.gather(weather.run(...), travel.run(...))` runs two coroutines concurrently — our fan-out.

Not a pip package — it’s in the Python standard library.
