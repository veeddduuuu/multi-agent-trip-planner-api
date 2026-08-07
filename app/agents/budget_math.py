"""Deterministic budget rollup + hard-cap enforcement (don't trust LLM arithmetic)."""

from __future__ import annotations

from app.memory.store import TripMemory
from app.models.schemas import BudgetBreakdown


def envelope_hint(cap: float, currency: str, nights: int, travelers: int) -> str:
    """Tell agents how to split a hard budget (targets; final total is enforced)."""
    lodging = cap * 0.35
    travel = cap * 0.25
    daily_pool = cap * 0.40
    per_night = lodging / max(nights, 1)
    per_day = daily_pool / max(nights, 1)
    return (
        f"STRICT HARD CAP: total spend MUST be ≤ {cap:.0f} {currency} "
        f"for {travelers} traveler(s). Never exceed this. Suggested split: "
        f"lodging ≤{lodging:.0f} (~{per_night:.0f}/night), "
        f"intercity travel ≤{travel:.0f} (pick ONE mode, not flight+train both), "
        f"food+activities ≤{daily_pool:.0f} (~{per_day:.0f}/day). "
        f"Prefer cheaper options when the cap is tight. No luxury spas/golf unless they fit."
    )


def remaining_daily_hint(memory: TripMemory) -> str:
    """How much is left for food+activities after selected travel + lodging."""
    r = memory.request
    cap = r.budget.amount
    travel = selected_travel_cost(memory)
    lodging = selected_lodging_cost(memory)
    remaining = max(cap - travel - lodging, 0.0)
    days = len(memory.itinerary.days) if memory.itinerary and memory.itinerary.days else max(
        _nights(memory), 1
    )
    per_day = remaining / max(days, 1)
    return (
        f"REMAINING for food+activities after travel+lodging: "
        f"{remaining:.0f} {r.budget.currency} total "
        f"(~{per_day:.0f}/day across {days} day(s)). Do not exceed this pool."
    )


def _nights(memory: TripMemory) -> int:
    from datetime import date

    r = memory.request
    try:
        return max(
            (date.fromisoformat(r.end_date) - date.fromisoformat(r.start_date)).days,
            1,
        )
    except ValueError:
        return 3


def selected_travel_cost(memory: TripMemory) -> float:
    """Count only the cheapest to_destination option to avoid double-counting."""
    if not memory.travel or not memory.travel.to_destination:
        return 0.0
    return min(leg.estimated_cost for leg in memory.travel.to_destination)


def selected_lodging_cost(memory: TripMemory) -> float:
    if not memory.hotels or not memory.hotels.recommendations:
        return 0.0
    # Prefer cheapest recommendation as the "selected" stay for math
    return min(h.total_estimate for h in memory.hotels.recommendations)


def daily_costs(memory: TripMemory) -> float:
    if not memory.itinerary:
        return 0.0
    return sum(d.estimated_cost for d in memory.itinerary.days)


def _scale_daily(memory: TripMemory, factor: float) -> None:
    if not memory.itinerary:
        return
    for day in memory.itinerary.days:
        day.estimated_cost = round(max(day.estimated_cost * factor, 0.0), 2)


def _scale_lodging(memory: TripMemory, factor: float) -> None:
    if not memory.hotels:
        return
    for h in memory.hotels.recommendations:
        h.total_estimate = round(max(h.total_estimate * factor, 0.0), 2)
        h.price_per_night = round(max(h.price_per_night * factor, 0.0), 2)


def _scale_travel(memory: TripMemory, factor: float) -> None:
    if not memory.travel:
        return
    for leg in memory.travel.to_destination:
        leg.estimated_cost = round(max(leg.estimated_cost * factor, 0.0), 2)


def _cut_category(current: float, excess: float) -> tuple[float, float]:
    """Return (scale_factor, excess_remaining) after cutting this category."""
    if current <= 0 or excess <= 0:
        return 1.0, excess
    cut = min(current, excess)
    factor = (current - cut) / current
    return factor, excess - cut


def enforce_hard_cap(memory: TripMemory) -> list[str]:
    """
    Mutate plan costs so the deterministic rollup is ≤ the hard cap.

    Cut order (most flexible first): daily food/activities → lodging → travel.
    Always succeeds for non-negative costs; returns notes describing forced cuts.
    """
    cap = memory.request.budget.amount
    currency = memory.request.budget.currency
    notes: list[str] = []

    total = selected_travel_cost(memory) + selected_lodging_cost(memory) + daily_costs(memory)
    if total <= cap:
        return notes

    excess = total - cap

    daily = daily_costs(memory)
    factor, excess = _cut_category(daily, excess)
    if factor < 1.0:
        _scale_daily(memory, factor)
        notes.append(
            f"Scaled daily food/activities to {factor:.0%} "
            f"so the plan stays ≤ {cap:.0f} {currency}."
        )

    if excess > 1e-9:
        lodging = selected_lodging_cost(memory)
        factor, excess = _cut_category(lodging, excess)
        if factor < 1.0:
            _scale_lodging(memory, factor)
            notes.append(
                f"Scaled lodging estimates to {factor:.0%} "
                f"to fit the hard cap of {cap:.0f} {currency}."
            )

    if excess > 1e-9:
        travel = selected_travel_cost(memory)
        factor, excess = _cut_category(travel, excess)
        if factor < 1.0:
            _scale_travel(memory, factor)
            notes.append(
                f"Scaled travel estimates to {factor:.0%} "
                f"to fit the hard cap of {cap:.0f} {currency}."
            )

    # Floating-point / rounding safety: shave until rollup ≤ cap.
    for _ in range(3):
        total = (
            selected_travel_cost(memory)
            + selected_lodging_cost(memory)
            + daily_costs(memory)
        )
        if round(total, 2) <= round(cap, 2):
            break
        shave = total - cap
        days = memory.itinerary.days if memory.itinerary else []
        if days and daily_costs(memory) > 0:
            per = shave / len(days)
            for day in days:
                day.estimated_cost = round(max(day.estimated_cost - per, 0.0), 2)
            notes.append(
                f"Trimmed daily costs by {shave:.2f} {currency} to clear rounding overage."
            )
            continue
        if memory.hotels and memory.hotels.recommendations:
            target = min(memory.hotels.recommendations, key=lambda h: h.total_estimate)
            target.total_estimate = round(max(target.total_estimate - shave, 0.0), 2)
            if target.nights > 0:
                target.price_per_night = round(target.total_estimate / target.nights, 2)
            notes.append(
                f"Trimmed lodging by {shave:.2f} {currency} to clear rounding overage."
            )
            continue
        if memory.travel and memory.travel.to_destination:
            target = min(memory.travel.to_destination, key=lambda leg: leg.estimated_cost)
            target.estimated_cost = round(max(target.estimated_cost - shave, 0.0), 2)
            notes.append(
                f"Trimmed travel by {shave:.2f} {currency} to clear rounding overage."
            )

    return notes


def reconcile_budget(
    memory: TripMemory,
    *,
    suggestions: list[str] | None = None,
) -> BudgetBreakdown:
    """Sum real plan numbers; split daily pool 50/50 food vs activities."""
    r = memory.request
    travel = selected_travel_cost(memory)
    lodging = selected_lodging_cost(memory)
    daily = daily_costs(memory)
    food = daily * 0.5
    activities = daily * 0.5
    misc = 0.0
    total = travel + lodging + food + activities + misc
    cap = r.budget.amount
    variance = total - cap
    return BudgetBreakdown(
        travel=round(travel, 2),
        lodging=round(lodging, 2),
        food=round(food, 2),
        activities=round(activities, 2),
        misc=round(misc, 2),
        total=round(total, 2),
        currency=r.budget.currency,
        within_budget=round(total, 2) <= round(cap, 2),
        variance=round(variance, 2),
        suggestions=suggestions or [],
    )
