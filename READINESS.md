# Production readiness review: churn-classifier v3

Reviewed on 2026-12-16. "none" marks a row without evidence yet: these are the open risks.

| Area | Question | Where in your project | Evidence |
|---|---|---|---|
| Reproducibility | Can anyone rebuild this exact model from a commit? | Git, uv.lock, DVC, dvc.lock | `uv.lock` and `dvc.lock` committed; a fresh clone + `dvc pull` + `dvc repro` reproduced test ROC AUC 0.8429 (data-v1, Lab 1.4) and 0.8571 in a clean container (Lab 3.3); v3 = run `dd379ef1...` at commit `61bb5c1` (tag `data-v2`) |
| Data | Is the input validated? Is the data versioned and documented? | pandera, Pydantic, DVC, case study | `src/churn/schema.py` (pandera contract: `prepare` fails fast, batch scoring quarantines: 999 scored / 1 quarantined in Lab 3.1); Pydantic `PredictRequest` returns 422 (3 counted by Prometheus in Lab 4.1); DVC tags `data-v1`, `data-v2` on the remote |
| Quality | Does it pass a quality gate, beat a baseline, behave sensibly on slices? | evaluate, model tests | `params.yaml` `evaluate.min_roc_auc` gate in `dvc.yaml` (failed on purpose at 0.9 in Lab 2.1); `tests/test_model.py`: beats the majority baseline, invariance and directional tests, senior slice and equal-opportunity tests; `uv run pytest`: all pass |
| Lineage | From a prediction, can we find the model, run, data and code? | model version in responses, registry tags, MLflow | every response and every line of `logs/predictions.jsonl` carries `model_version`; registry version 3 links to its run, the run logs `git_commit` 61bb5c1, whose `customers.csv.dvc` gives the data hash (tag `data-v2`); version 2 has the tag `replaced_by: 3` |
| Delivery | Is it built, tested and published automatically? Can we roll back in minutes? | CI/CD, image tags, aliases | `.github/workflows/ci.yml` (schema-valid, rehearsed in a clean container) but **never run on GitHub: none** for a green CI run or a published image; rollback rehearsed: alias + export + rebuild in 20 s (Lab 4.3), `kubectl rollout undo` (Lab 3.4), automatic canary rollback (Lab 4.4) |
| Operations | Do we see latency, errors, inputs, predictions? Who is alerted? | Prometheus, Grafana, alerts | `monitoring/alerts.yml`: `ApiDown`, `HighLatencyP95`, `ChurnRateShift` (pending 13:13:30, firing 13:14:29 on drifted traffic, Lab 4.1); Grafana dashboard `churn-api.json`; **nobody is alerted: no Alertmanager, no on-call (none)** |
| Drift | Will we notice when it degrades? Is retraining defined? | drift report, retraining loop | `src/churn/monitoring.py`, results in `monitoring/DRIFT.md` (weeks 7/8/9); one full loop done: data-v2 → v3 @challenger → promoted on week 8 (bootstrap +0.098 [+0.062, +0.137]) → served → clean report; schedule only designed (`.github/workflows/drift-check.yml`), **not running: none** |
| Documentation | Is there a model card with intended and out-of-scope uses? | MODEL_CARD.md | `MODEL_CARD.md` describes v3: intended and out-of-scope uses, data-v2, metrics, slices, rollback command |
| Responsibility | Are risks for people assessed? Is there human oversight? | the AI Act assessment of Step 9 | assessment below; human oversight: the model only ranks, an agent makes the call; senior slice monitored offline only, **no fairness check on live traffic: none** |

## Open risks before a real launch

1. CI/CD has never run on GitHub: no green run, no published image (Lab 3.3, GitHub part).
2. Alerts fire but reach nobody: add Alertmanager and an on-call route.
3. The drift check is manual: schedule it (`drift-check.yml`) with access to the registry and
   to labelled production data.
4. Fairness is checked on the test set only, not on production weeks.

## AI Act assessment (Step 9)

Assessed on 2026-12-16; to be reviewed by legal/compliance and revisited when the guidance evolves.

| Use case | Risk level | Deployment strategy and guardrails | Main governance measures |
|---|---|---|---|
| TelcoNova churn ranking (this model) | Minimal: marketing analytics, ranks customers for a call; a human decides and the outcome is an offer, not a refusal | canary (shadow first for a new feature set); error rate, latency, predicted churn share per variant, retention of called customers vs a control group | GDPR applies fully: purpose limitation, minimisation, retention period, pseudonymised ids; check that seniors are not offered less (slice tests) |
| TelcoNova credit check (24-month instalment plan) | High: creditworthiness assessment of natural persons is listed in Annex III | shadow against the current rules first, then canary with human review of every refusal | risk management system, data governance, technical documentation, decision logging, human oversight, explanations to applicants, GDPR Art. 22 (human intervention, right to contest) |
| CV ranking for a recruiting start-up | High: employment and recruitment (Annex III); historical hiring data often encodes discrimination | shadow only, with a fairness audit per protected group before any use; human review of every rejection | transparency to candidates, monitoring of selection rates per group, documented bias testing; not deploying at all is an acceptable outcome |
