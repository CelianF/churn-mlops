# Model card: churn-classifier v3

## Model details
Logistic regression (C = 1.0) in a scikit-learn pipeline: ratio features
(`avg_monthly_spend`, `calls_per_year`), scaling and one-hot encoding. Trained on
2026-12-16 on data v2. MLflow run `dd379ef160ad47ada260a0041fd34519`, Git commit `61bb5c1`.
Registry: `churn-classifier` version 3, alias `@champion` (replaces version 2, the same
algorithm trained on data v1, after the drift detected in Lab 4.2).
Rollback: `uv run python -m churn.registry alias champion 2`, then `make export` and
`docker compose up --build -d api` (rehearsed: 20 s).

## Intended use
Rank existing residential customers by risk of cancelling in the next month, to help
the retention team choose which customers to call (about 300 per week out of 5 000).

## Out-of-scope uses
Not for pricing, credit or any decision taken automatically without a human; not for
business customers or for new customers in their first month (no history).

## Training data
CRM export of 5 000 customers after the price increase (DVC tag `data-v2`), duplicates
removed, 80 % for training (4 000 customers). Churn rate 31 %. Version 2 was trained on
`data-v1`, the market before the increase.

## Evaluation data
The remaining 20 % (1 000 customers), stratified on churn, never used for model
selection (selection used 5-fold cross-validation on the training set).

## Metrics
| Metric | Value |
|---|---|
| ROC AUC (test set of data-v2) | 0.871 |
| ROC AUC (5-fold CV, train) | 0.876 |
| Precision / recall at threshold 0.5 | 0.70 / 0.63 |
| ROC AUC seniors (n = 159) vs others | 0.880 vs 0.870 (gap +0.010) |
| ROC AUC on the week after the price increase (600 customers) | 0.894 (v2: 0.796) |
| Gain over v2 on that week, paired bootstrap 95 % CI | +0.098 [+0.062, +0.137] |

## Limitations
Trained on one export of synthetic CRM data, after the price increase only: on customers
like the old market it scores about 0.73 (against 0.85 for v2), so if the increase were
reverted, retrain on v1 + v2. Performance degrades when prices, offers or the support
process change: monitored by the drift report (`monitoring/DRIFT.md`) and the
`ChurnRateShift` alert.

## Ethical considerations
Uses age group (`is_senior`): checked for ROC AUC and recall gaps (tests in
`tests/test_model.py`); must not lead to less favourable offers for seniors. Customer
data is personal data (GDPR): pseudonymised ids, access restricted.

## Owners
ML team. Business owner: head of retention.
