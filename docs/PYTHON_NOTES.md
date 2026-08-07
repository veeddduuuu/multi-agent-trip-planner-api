# Python notes used in this repo

Skim this when syntax looks unfamiliar. All examples appear in `app/`.

## Type hints

```python
def note(self, agent: str, message: str) -> None:
    ...

async def plan(self, request: TripPlanRequest) -> TripPlanResponse:
    ...
```

- `str`, `int`, `list[str]`, `dict[str, Any]` — types for humans + tools (mypy/editors).
- `X | None` means “optional” (Python 3.10+). Same as `Optional[X]`.

## `async` / `await`

```python
result = await self.llm.complete_json(...)
await asyncio.gather(self.weather.run(memory), self.travel.run(memory))
```

An `async def` function returns a **coroutine**. You must `await` it (or schedule it). FastAPI runs these on an event loop so other requests aren’t stuck during Groq latency.

## Classes & ABC

```python
class BaseAgent(ABC, Generic[T]):
    @abstractmethod
    def build_user_prompt(self, memory: TripMemory) -> str:
        ...
```

- `ABC` + `@abstractmethod` = subclasses **must** implement those methods.
- `Generic[T]` ties the agent to its Pydantic output type (`WeatherAgent` → `WeatherReport`).

## Dataclasses

```python
@dataclass
class TripMemory:
    request: TripPlanRequest
    log: list[str] = field(default_factory=list)
```

Auto-generates `__init__`. Use `default_factory=list` (not `= []`) so each instance gets its own list.

## Pydantic models vs dataclasses

| | Dataclass | Pydantic |
|--|-----------|----------|
| Use here | Internal memory | API I/O + LLM JSON |
| Validates input | No | Yes |
| `.model_dump()` | No | Yes |

## f-strings

```python
f"Plan weather for {r.destination} from {r.start_date}"
```

## Imports & packages

`app` is a package because of `app/__init__.py`. Run from project root:

```bash
uvicorn app.main:app --reload
```

so `from app.config import get_settings` resolves.

## `from __future__ import annotations`

Lets you use modern type syntax and forward references more freely. You’ll see it at the top of several modules.

## `assert` in orchestrator

```python
assert memory.weather and memory.travel
```

After the pipeline, slots should be filled. If an agent failed silently, assert blows up early (dev-friendly). Don’t rely on asserts for user-facing validation — we already validate the HTTP body with Pydantic.

## Walrus / extras we didn’t use

No walrus `:=`, no metaclasses, no decorators beyond `@abstractmethod` / FastAPI’s `@router`. Keep reading the agent files — they’re intentionally short.
