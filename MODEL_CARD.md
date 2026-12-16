# Model card: churn-classifier v2

## Model details
Logistic regression (C = 1.0) in a scikit-learn pipeline: ratio features
(`avg_monthly_spend`, `calls_per_year`), scaling and one-hot encoding. Trained on
2026-12-16. MLflow run `252094fb3e3345cdb4aba754381b39ea`, Git commit `fa305a8`.
Registry: `churn-classifier` version 2, alias `@champion` (replaces version 1, a random
forest).

## Intended use
Rank existing residential customers by risk of cancelling in the next month, to help
the retention team choose which customers to call (about 300 per week out of 5 000).

## Out-of-scope uses
Not for pricing, credit or any decision taken automatically without a human; not for
business customers or for new customers in their first month (no history).

## Training data
CRM export of 5 000 customers (DVC tag `data-v1`, md5 `b71192fb...`), duplicates removed,
80 % for training (4 000 customers). Churn rate 27 %.

## Evaluation data
The remaining 20 % (1 000 customers), stratified on churn, never used for model
selection (selection used 5-fold cross-validation on the training set).

## Metrics
| Metric | Value |
|---|---|
| ROC AUC (test) | 0.857 |
| ROC AUC (5-fold CV, train) | 0.824 |
| Precision / recall at threshold 0.5 | 0.70 / 0.52 |
| ROC AUC seniors (n = 169) vs others | 0.844 vs 0.859 (gap -0.015) |
| Gain over v1, paired bootstrap 95 % CI | +0.014 [+0.006, +0.023] |

## Limitations
Trained on one export of synthetic CRM data; performance will degrade if prices, offers
or the support process change (drift monitoring planned, Day 4). On a 600-customer
week, v1 and v2 cannot be told apart (bootstrap interval contains 0). Within the team's
capacity (60 calls per 1 000 customers), the random forest v1 earns about the same
expected profit.

## Ethical considerations
Uses age group (`is_senior`): checked for ROC AUC and recall gaps (tests in
`tests/test_model.py`); must not lead to less favourable offers for seniors. Customer
data is personal data (GDPR): pseudonymised ids, access restricted.

## Owners
ML team. Business owner: head of retention.
