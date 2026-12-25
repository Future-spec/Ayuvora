# Two forecast versions

The project has two forecast versions. Both are in this repository as git
branches. Render runs one branch per service.

| Version | Git branch | Risk forecast model | Clinic demand model |
| --- | --- | --- | --- |
| Light (fast) | `main` | Least-squares linear trend, with transparent naive-persistence selection when backtesting wins | Least-squares trend + 7-day seasonal shape, with a 7-day moving-average fallback for short series |
| Original | `original-version` | Holt's Linear Trend (statsmodels) | Holt-Winters (statsmodels) |

## Which model code is where

Only three files differ:

- `scripts/forecast_risk.py`
- `models/forecasting.py`
- `backend/requirements.txt` (`original-version` also needs `statsmodels`)

Everything else is the same: upload, preprocessing, risk scores, alerts, H3
map and the frontend.

## Use a version

```bash
git checkout main              # light version
git checkout original-version  # original version
```

To run the original version on Render, set the service branch to
`original-version` in Render: Settings -> Build & Deploy -> Branch.

## Notes

- The original version fits statsmodels models for every area and every
  backtest window. On Render's free CPU this can take more than 4 minutes, and
  the request can time out before it finishes.
- The light version uses closed-form fits. It gives the same output shape in a
  few seconds, so it is the safer choice for the free plan.
- Change the models on `main` only. To refresh the original version, merge
  `main` into `original-version` and then restore the three files above from
  the `original-version` history.
