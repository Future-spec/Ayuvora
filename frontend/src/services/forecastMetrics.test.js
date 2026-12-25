import test from 'node:test'
import assert from 'node:assert/strict'
import { riskMetrics, clinicMetrics } from './forecastMetrics.js'

const backtesting = {
  sufficient_data: true,
  windows: 4,
  holt_mae: 1.1,
  holt_rmse: 1.2,
  naive_mae: 2.1,
  naive_rmse: 2.2,
  seasonal_naive_mae: 3.1,
  seasonal_naive_rmse: 3.2,
}

test('risk metrics follow the selected trend or persistence model', () => {
  assert.deepEqual(riskMetrics({ selected_model: 'holt_linear_trend', backtesting }),
    { mae: 1.1, rmse: 1.2, windows: 4 })
  assert.deepEqual(riskMetrics({ selected_model: 'naive_persistence', backtesting }),
    { mae: 2.1, rmse: 2.2, windows: 4 })
})

test('clinic metrics distinguish trend, seasonal naive, and moving average', () => {
  assert.deepEqual(clinicMetrics({ selected_model: 'seasonal_linear_trend', backtesting }),
    { mae: 1.1, rmse: 1.2, windows: 4 })
  assert.deepEqual(clinicMetrics({ selected_model: 'seasonal_naive', backtesting }),
    { mae: 3.1, rmse: 3.2, windows: 4 })
  assert.deepEqual(clinicMetrics({ selected_model: 'moving_average', backtesting }),
    { mae: null, rmse: null, windows: null })
})

test('missing or insufficient backtesting never borrows another model metric', () => {
  assert.deepEqual(clinicMetrics({ selected_model: 'moving_average', backtesting: { ...backtesting, sufficient_data: false } }),
    { mae: null, rmse: null, windows: null })
  assert.deepEqual(riskMetrics({ selected_model: 'unknown', backtesting }),
    { mae: null, rmse: null, windows: null })
  assert.deepEqual(clinicMetrics({ selected_model: 'seasonal_naive', backtesting: { ...backtesting, seasonal_naive_rmse: null } }),
    { mae: 3.1, rmse: null, windows: 4 })
})
