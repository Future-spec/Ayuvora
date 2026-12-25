// Backtest field names are retained for API compatibility; on main, "holt"
// fields describe the least-squares model, not a statsmodels Holt fit.
function metricsFor(area, fields) {
  const backtesting = area?.backtesting
  if (!backtesting?.sufficient_data || !fields) return { mae: null, rmse: null, windows: null }
  return {
    mae: backtesting[fields[0]] ?? null,
    rmse: backtesting[fields[1]] ?? null,
    windows: backtesting.windows ?? null,
  }
}

export function riskMetrics(area) {
  const fields = {
    holt_linear_trend: ['holt_mae', 'holt_rmse'],
    naive_persistence: ['naive_mae', 'naive_rmse'],
  }
  return metricsFor(area, fields[area?.selected_model])
}

export function clinicMetrics(area) {
  const fields = {
    seasonal_linear_trend: ['holt_mae', 'holt_rmse'],
    holt_winters: ['holt_mae', 'holt_rmse'],
    seasonal_naive: ['seasonal_naive_mae', 'seasonal_naive_rmse'],
  }
  return metricsFor(area, fields[area?.selected_model])
}
