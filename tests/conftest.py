"""Shared fixtures: small datasets and a model trained once per test session."""

from __future__ import annotations

import joblib
import pandas as pd
import pytest

from churn.data import generate_customers
from churn.features import build_pipeline, split_xy

# A small, fast forest: the tests check behaviour, not the best possible score.
# 60 trees of depth 6 train in about a second, so the whole suite stays fast.
PARAMS = {
    "seed": 0,
    "train": {
        "model": "random_forest",
        "random_forest": {"n_estimators": 60, "max_depth": 6, "min_samples_leaf": 5},
    },
}


# scope="session": built once and shared by every test that asks for it. The fixtures
# below are read-only by convention: a test that needs to modify the data takes a copy.
@pytest.fixture(scope="session")
def customers() -> pd.DataFrame:
    """3 000 synthetic customers, with the duplicates and missing totals of the CRM export."""
    return generate_customers(3000, seed=1)


@pytest.fixture(scope="session")
def model(customers):
    """The pipeline trained on the first 2 000 customers; the last 1 000 stay unseen."""
    X, y = split_xy(customers.iloc[:2000])
    return build_pipeline(PARAMS["train"], PARAMS["seed"]).fit(X, y)


@pytest.fixture(scope="session")
def model_file(model, tmp_path_factory):
    """The model saved like a pipeline output, for the API tests that load it from disk."""
    # tmp_path_factory: a temporary folder deleted by pytest, never the real models/.
    path = tmp_path_factory.mktemp("model") / "model.joblib"
    joblib.dump(model, path)
    # The API reads its version next to the model, as in models/metadata.json.
    (path.parent / "metadata.json").write_text('{"version": "test"}')
    return path
