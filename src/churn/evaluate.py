"""Stage 3 of the pipeline: measure the model on the held-out test set.

Writes reports/metrics.json (read by "dvc metrics") and fails when ROC AUC is below
the quality gate.

python -m churn.evaluate
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score

from churn.config import load_params
from churn.features import split_xy

REPORTS_DIR = Path("reports")


def compute_metrics(model: Any, df: pd.DataFrame, threshold: float = 0.5) -> dict[str, float]:
    """Ranking metric (ROC AUC) and decision metrics at ``threshold``, rounded to 4 digits."""
    X, y = split_xy(df)
    proba = model.predict_proba(X)[:, 1]  # probability of churn
    pred = (proba >= threshold).astype(int)  # the decision: call the customer or not
    metrics = {
        "roc_auc": roc_auc_score(y, proba),
        "f1": f1_score(y, pred),
        "precision": precision_score(y, pred, zero_division=0),
        "recall": recall_score(y, pred),
        "accuracy": accuracy_score(y, pred),
    }
    return {name: round(float(value), 4) for name, value in metrics.items()}


def main() -> None:
    params = load_params()  # the threshold and the quality gate come from params.yaml
    test = pd.read_csv(Path(params["data"]["processed_dir"]) / "test.csv")  # never seen in training
    model = joblib.load("models/model.joblib")  # the output of the train stage
    metrics = compute_metrics(model, test, params["evaluate"]["threshold"])

    # metrics.json is a DVC "metrics" output, kept in Git and compared between commits.
    REPORTS_DIR.mkdir(exist_ok=True)
    (REPORTS_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    print("evaluate:", ", ".join(f"{k}={v}" for k, v in metrics.items()))

    # The quality gate: a non-zero exit code fails "dvc repro", the CI job and the merge.
    gate = params["evaluate"]["min_roc_auc"]
    if metrics["roc_auc"] < gate:
        print(f"QUALITY GATE FAILED: roc_auc {metrics['roc_auc']} < {gate}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
