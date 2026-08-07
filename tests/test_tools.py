"""Unit tests for Open-Meteo helpers and India news query building."""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from unittest.mock import patch

from app.tools.safety_india_news import _build_query, fetch_india_safety_news
from app.tools.weather_open_meteo import (
    _clamp_forecast_window,
    wmo_condition,
)


class WeatherToolTests(unittest.TestCase):
    def test_wmo_known_code(self) -> None:
        self.assertEqual(wmo_condition(61), "slight rain")
        self.assertIn("code", wmo_condition(12345))

    def test_clamp_past_dates_no_forecast(self) -> None:
        start = date.today() - timedelta(days=10)
        end = date.today() - timedelta(days=5)
        _, _, notes, can = _clamp_forecast_window(start, end)
        self.assertFalse(can)
        self.assertTrue(notes)

    def test_clamp_far_future_no_forecast(self) -> None:
        start = date.today() + timedelta(days=40)
        end = start + timedelta(days=3)
        _, _, notes, can = _clamp_forecast_window(start, end)
        self.assertFalse(can)
        self.assertTrue(notes)

    def test_clamp_near_term_ok(self) -> None:
        start = date.today() + timedelta(days=1)
        end = start + timedelta(days=2)
        cs, ce, _, can = _clamp_forecast_window(start, end)
        self.assertTrue(can)
        self.assertEqual(cs, start)
        self.assertEqual(ce, end)


class SafetyNewsTests(unittest.IsolatedAsyncioTestCase):
    def test_build_query_includes_place_and_risk(self) -> None:
        q = _build_query("Manali")
        self.assertIn("Manali", q)
        self.assertIn("flood", q)
        self.assertIn("India", q)

    async def test_missing_key_graceful(self) -> None:
        with patch("app.tools.safety_india_news.get_settings") as gs:
            gs.return_value.news_api_key = ""
            result = await fetch_india_safety_news("Goa")
        self.assertFalse(result.configured)
        self.assertFalse(result.ok)
        self.assertIn("NEWS_API_KEY", result.to_prompt_block())


if __name__ == "__main__":
    unittest.main()
