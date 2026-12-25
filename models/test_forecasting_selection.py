"""Integrated clinic forecasting must report the model that produced predictions."""

import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from models import forecasting


def daily_features(days):
    return pd.DataFrame({
        "date": pd.date_range("2026-08-01", periods=days),
        "area_id": ["A"] * days,
        "clinic_visits": [float(10 + i % 7) for i in range(days)],
    })


class ForecastSelectionTests(unittest.TestCase):
    def test_seasonal_linear_trend_identifier(self):
        result = forecasting.forecast_area("A", "Area A", daily_features(35))
        self.assertEqual(result["selected_model"], "seasonal_linear_trend")
        self.assertIn("Least-squares", result["model_name"])

    def test_short_series_keeps_moving_average_identifier(self):
        result = forecasting.forecast_area("A", "Area A", daily_features(7))
        self.assertEqual(result["selected_model"], "moving_average")
        self.assertIn("moving average", result["model_name"])
        self.assertFalse(result["backtesting"]["sufficient_data"])

    def test_seasonal_naive_identifier_when_predictor_selects_it(self):
        with patch.object(forecasting, "fit_and_forecast", return_value=(np.ones(14), "seasonal_naive")):
            result = forecasting.forecast_area("A", "Area A", daily_features(35))
        self.assertEqual(result["selected_model"], "seasonal_naive")
        self.assertIn("Seasonal naive", result["model_name"])

    def test_fallback_does_not_borrow_another_models_interval(self):
        backtest = {"sufficient_data": True, "holt_errors": [1.0] * 14,
                    "naive_errors": [2.0] * 14, "windows": 1}
        with patch.object(forecasting, "_backtest_clinic", return_value=backtest):
            result = forecasting.forecast_area("A", "Area A", daily_features(7))
        self.assertEqual(result["selected_model"], "moving_average")
        self.assertFalse(result["uncertainty"]["available"])


if __name__ == "__main__":
    unittest.main()
