# Drift and performance reports (Lab 4.2)

Reference: `data/processed/train.csv` (data v1, 4 000 rows). Model: champion v2 (logistic
regression, offline test ROC AUC 0.8571). 600 customers per week, sent through the API by
`churn.simulate`, with their labels saved in `data/production/labeled_<seed>.csv`.

Command (one JSON report per week in `reports/`, not committed):

```
uv run python -m churn.monitoring --current data/production/labeled_<N>.csv \
    --model models/champion/model.joblib --multivariate --estimate --out reports/drift-week<N>.json
```

| Week | `--drift` | Features with PSI > 0.2 | Dataset drift | Domain classifier AUC | ROC AUC (real) | Recommendation |
|---|---|---|---|---|---|---|
| 7 | 0.0 | none (max 0.026) | False (0 %) | 0.483 | 0.846 | no action |
| 8 | 1.0 | monthly_charges 0.372, support_calls 0.433 | True (29 %) | 0.821 | 0.796 | retrain |
| 9 | 0.6 | monthly_charges 0.230 | False (14 %) | 0.689 | 0.770 | retrain |

Estimate without labels (`--estimate`) against reality:

| Week | Estimated precision | Real precision | Estimated churn rate | Real churn rate |
|---|---|---|---|---|
| 7 | 0.659 | 0.661 | 27.8 % | 28.7 % |
| 8 | 0.731 | 0.485 | 45.0 % | 27.8 % |
| 9 | 0.711 | 0.550 | 37.5 % | 30.3 % |

## What each signal saw

- **Week 7 (normal)**: every PSI is below 0.03 and the domain classifier cannot tell the
  week from the training data (AUC 0.48, a coin toss). The ROC AUC gap (0.846 vs 0.857) is
  sampling noise on 600 customers, well inside the 0.05 tolerance. No action.
- **Week 8 (after the price increase)**: data drift on `monthly_charges` (mean 60.8 → 74.9 €)
  and `support_calls`; `contract` moves too (PSI 0.157: moderate, watched but not flagged,
  although its chi-squared p-value is 0: the p-value says the change is real, the PSI says
  it is not big enough). The ROC AUC falls by 0.06 with the same model and code: this is
  **concept drift** (support calls no longer mean churn, prices matter more). The churn rate
  itself barely moves (27.8 %): little prior drift.
- **Week 9 (intermediate)**: only one feature crosses the PSI threshold, so the per-feature
  verdict says "no dataset drift", yet the ROC AUC has already dropped to 0.770. The domain
  classifier (AUC 0.689 > 0.6) combines the small shifts and catches it. Lesson: input drift
  is an early but incomplete signal; monitor the multivariate signal and the real
  performance, and get labels as early as possible.
- **Estimate without labels**: excellent on the normal week, badly and reassuringly wrong
  under concept drift (0.73 promised vs 0.49 real on week 8). The gap between estimated and
  real precision, once labels arrive, is itself a concept-drift signal.
- **Prediction log** (`logs/predictions.jsonl`, all traffic since Lab 4.1, no labels): drift
  only, 29 % of features; its verdict depends on the mix of normal and drifted traffic, which
  is why a report always covers one window.
