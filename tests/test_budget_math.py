"""Unit tests for deterministic budget rollup and hard-cap enforcement."""

from __future__ import annotations

import unittest

from app.agents.budget_math import enforce_hard_cap, reconcile_budget
from app.memory.store import TripMemory
from app.models.schemas import (
    BudgetInput,
    HotelOption,
    HotelsPlan,
    ItineraryDay,
    ItineraryPlan,
    TravelLeg,
    TravelPlan,
    TripPlanRequest,
)


def _memory(*, cap: float = 1000.0) -> TripMemory:
    return TripMemory(
        request=TripPlanRequest(
            destination="Lisbon",
            start_date="2026-09-01",
            end_date="2026-09-04",
            budget=BudgetInput(amount=cap, currency="USD"),
            travelers=2,
        )
    )


def _fill_expensive(memory: TripMemory) -> None:
    memory.travel = TravelPlan(
        summary="fly",
        to_destination=[
            TravelLeg(
                **{
                    "mode": "flight",
                    "from": "NYC",
                    "to": "LIS",
                    "duration_hours": 7,
                    "estimated_cost": 800,
                    "notes": "",
                }
            ),
            TravelLeg(
                **{
                    "mode": "bus",
                    "from": "NYC",
                    "to": "LIS",
                    "duration_hours": 48,
                    "estimated_cost": 200,
                    "notes": "",
                }
            ),
        ],
    )
    memory.hotels = HotelsPlan(
        summary="stays",
        recommendations=[
            HotelOption(
                name="Fancy",
                area="Baixa",
                type="hotel",
                nights=3,
                price_per_night=200,
                total_estimate=600,
                why="central",
            ),
            HotelOption(
                name="Cheap",
                area="Alfama",
                type="hostel",
                nights=3,
                price_per_night=40,
                total_estimate=120,
                why="budget",
            ),
        ],
    )
    memory.itinerary = ItineraryPlan(
        summary="days",
        days=[
            ItineraryDay(
                date="2026-09-01",
                theme="arrive",
                morning="walk",
                afternoon="museum",
                evening="dinner",
                estimated_cost=150,
            ),
            ItineraryDay(
                date="2026-09-02",
                theme="explore",
                morning="castle",
                afternoon="beach",
                evening="fado",
                estimated_cost=200,
            ),
            ItineraryDay(
                date="2026-09-03",
                theme="depart",
                morning="market",
                afternoon="pack",
                evening="flight",
                estimated_cost=100,
            ),
        ],
    )


class BudgetMathTests(unittest.TestCase):
    def test_rollup_uses_cheapest_travel_and_lodging(self) -> None:
        memory = _memory(cap=1000)
        _fill_expensive(memory)
        draft = reconcile_budget(memory)
        # cheapest travel 200 + cheapest lodging 120 + daily 450 = 770
        self.assertEqual(draft.travel, 200)
        self.assertEqual(draft.lodging, 120)
        self.assertEqual(draft.food, 225)
        self.assertEqual(draft.activities, 225)
        self.assertEqual(draft.total, 770)
        self.assertTrue(draft.within_budget)
        self.assertEqual(draft.variance, -230)

    def test_strict_cap_no_tolerance(self) -> None:
        memory = _memory(cap=769)
        _fill_expensive(memory)
        draft = reconcile_budget(memory)
        self.assertFalse(draft.within_budget)
        self.assertEqual(draft.total, 770)

    def test_enforce_scales_daily_first(self) -> None:
        memory = _memory(cap=500)
        _fill_expensive(memory)
        # before: 200+120+450=770 → over by 270 → cut all 450 daily → left 320 under
        notes = enforce_hard_cap(memory)
        draft = reconcile_budget(memory, suggestions=notes)
        self.assertTrue(draft.within_budget)
        self.assertLessEqual(draft.total, 500)
        self.assertEqual(draft.travel, 200)
        self.assertEqual(draft.lodging, 120)
        self.assertAlmostEqual(draft.food + draft.activities, 180, places=2)
        self.assertTrue(any("daily" in n.lower() for n in notes))

    def test_enforce_scales_lodging_and_travel_when_needed(self) -> None:
        memory = _memory(cap=100)
        _fill_expensive(memory)
        notes = enforce_hard_cap(memory)
        draft = reconcile_budget(memory, suggestions=notes)
        self.assertTrue(draft.within_budget)
        self.assertLessEqual(draft.total, 100)
        self.assertEqual(draft.food + draft.activities, 0)
        self.assertTrue(notes)

    def test_enforce_noop_when_already_under(self) -> None:
        memory = _memory(cap=5000)
        _fill_expensive(memory)
        notes = enforce_hard_cap(memory)
        self.assertEqual(notes, [])
        draft = reconcile_budget(memory)
        self.assertEqual(draft.total, 770)
        self.assertTrue(draft.within_budget)


if __name__ == "__main__":
    unittest.main()
