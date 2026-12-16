"""Feature engineering and model definition, packed into one scikit-learn Pipeline.

Keeping preprocessing and model in the same object guarantees that training and serving
apply exactly the same transformations (no training/serving skew).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

# The column to predict: 1 if the customer left, 0 otherwise.
TARGET = "churn"
ID_COLUMN = "customer_id"  # an identifier: never a feature
# The explicit list of model inputs is a contract: a new column in the CRM export never
# enters the model silently, and the column order is always the same.
NUMERIC_FEATURES = ["tenure_months", "monthly_charges", "total_charges", "support_calls"]
CATEGORICAL_FEATURES = ["contract", "payment_method", "internet_service"]
BINARY_FEATURES = ["is_senior"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES + BINARY_FEATURES


class RatioFeatures(BaseEstimator, TransformerMixin):
    """Fill missing total charges, then add two domain features: average monthly spend
    and support calls per year of tenure.

    Because this step lives inside the pipeline, the API gets the same treatment as the
    training data: a missing ``total_charges`` is handled identically in both places.
    """

    def fit(self, X: pd.DataFrame, y: Any = None) -> RatioFeatures:
        # Nothing to learn: the rules below are domain knowledge, not statistics. A
        # transformer that learned something (a mean, a list of categories) would store it
        # here, from the training data only, which is what prevents leakage.
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        X = X.copy()  # never modify the caller's DataFrame
        # A missing total means "not billed yet": tenure x price is 0 for a new customer.
        estimate = X["tenure_months"] * X["monthly_charges"]
        X["total_charges"] = X["total_charges"].astype(float).fillna(estimate)
        # clip(lower=1) avoids a division by zero for brand-new customers (tenure 0). The
        # property-based tests of Lab 1.3 find the bug in seconds if this line is removed.
        tenure = X["tenure_months"].clip(lower=1)
        X["avg_monthly_spend"] = (
            X["total_charges"] / tenure
        )  # what the customer really paid per month
        X["calls_per_year"] = X["support_calls"] / (
            tenure / 12.0
        )  # support intensity, whatever the tenure
        return X


def build_preprocessor() -> ColumnTransformer:
    """Scale the numbers, one-hot encode the categories, keep the binary flag as is."""
    # The raw numbers plus the two columns created by RatioFeatures.
    numeric = NUMERIC_FEATURES + ["avg_monthly_spend", "calls_per_year"]
    return ColumnTransformer(
        [
            # Scaling makes the coefficients of the logistic regression comparable.
            ("num", StandardScaler(), numeric),
            # handle_unknown="ignore": an unseen category becomes all zeros instead of an
            # error, so the API keeps answering; the data contract and the drift
            # monitoring are responsible for noticing it.
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
            ("bin", "passthrough", BINARY_FEATURES),  # already 0/1: nothing to transform
        ]
    )


def build_model(train_params: dict[str, Any], seed: int) -> BaseEstimator:
    """The classifier named in params.yaml, with its hyperparameters and the seed."""
    name = train_params["model"]
    hyper = train_params.get(name, {})  # the section of params.yaml named after the model
    if name == "logistic_regression":
        # max_iter=1000: enough iterations for the solver to converge on our data.
        return LogisticRegression(max_iter=1000, random_state=seed, **hyper)
    if name == "random_forest":
        # n_jobs=-1: the trees are trained in parallel, on every core.
        return RandomForestClassifier(random_state=seed, n_jobs=-1, **hyper)
    # A typo in params.yaml fails loudly, with the bad name.
    raise ValueError(f"unknown model: {name!r}")


def build_pipeline(train_params: dict[str, Any], seed: int) -> Pipeline:
    """Raw columns in, churn probability out: one object for training and serving."""
    return Pipeline(
        [
            ("ratios", RatioFeatures()),  # 1. fill totals, add the two ratios
            ("preprocess", build_preprocessor()),  # 2. scale and encode
            ("model", build_model(train_params, seed)),  # 3. the classifier
        ]
    )


def split_xy(df: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    """Keep only the model features (the id never reaches the model)."""
    return df[FEATURES], df[TARGET].to_numpy()
