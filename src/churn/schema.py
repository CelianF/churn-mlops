"""Data contract of the raw customer file, checked with pandera.

A schema is executable documentation: it states what "valid data" means and stops the
pipeline as soon as an upstream change breaks that promise.
"""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa  # the pandas API of pandera

from churn.data import CONTRACTS, INTERNET_SERVICES, PAYMENT_METHODS

RAW_SCHEMA = pa.DataFrameSchema(
    {
        # Identity: one row per customer (duplicates are removed by prepare.clean).
        "customer_id": pa.Column(str, unique=True),
        # Ranges: values outside them are export bugs, not rare customers.
        "tenure_months": pa.Column(int, pa.Check.in_range(0, 72)),
        "monthly_charges": pa.Column(float, pa.Check.in_range(0, 500)),
        # The only column allowed to be empty: new customers are not billed yet.
        "total_charges": pa.Column(float, pa.Check.ge(0), nullable=True),
        # Domains: an unknown category stops training instead of becoming a silent zero.
        "contract": pa.Column(str, pa.Check.isin(CONTRACTS)),
        "payment_method": pa.Column(str, pa.Check.isin(PAYMENT_METHODS)),
        "internet_service": pa.Column(str, pa.Check.isin(INTERNET_SERVICES)),
        "support_calls": pa.Column(int, pa.Check.ge(0)),  # a count: never negative
        "is_senior": pa.Column(int, pa.Check.isin([0, 1])),
        "churn": pa.Column(int, pa.Check.isin([0, 1])),  # the label: required for training
    },
    # A rule on the whole table: total charges cannot exceed tenure x monthly price
    # by more than 10 % (+1 for rounding). Missing totals are allowed.
    checks=pa.Check(
        lambda df: (
            df["total_charges"].isna()
            | (df["total_charges"] <= df["tenure_months"] * df["monthly_charges"] * 1.10 + 1.0)
        ),
        error="total_charges inconsistent with tenure_months x monthly_charges",
    ),
    name="raw_customers",
    # coerce: "14" read as text becomes the integer 14; a value that cannot be converted
    # ("abc") is reported as an error of the column.
    coerce=True,
    strict=True,  # an unexpected column is an error, not a silent extra
)

# The same contract for scoring: no label yet.
SCORING_SCHEMA = RAW_SCHEMA.remove_columns(["churn"]).set_name("scoring_customers")


class BatchError(ValueError):
    """The batch as a whole is unusable (too small, too empty): stop, do not quarantine."""


def check_batch(df: pd.DataFrame, min_rows: int = 100, max_missing: float = 0.05) -> None:
    """Checks on the whole batch, that a row-level schema cannot express."""
    if len(df) < min_rows:
        raise BatchError(f"only {len(df)} rows (minimum {min_rows}): incomplete export?")
    # Share of missing values per column (total_charges may legitimately be empty).
    missing = df.drop(columns=["total_charges"], errors="ignore").isna().mean()
    too_empty = missing[missing > max_missing]  # the columns above 5 % of missing values
    if not too_empty.empty:
        raise BatchError(f"columns too empty: {too_empty.round(3).to_dict()}")


def quarantine(
    df: pd.DataFrame, schema: pa.DataFrameSchema = SCORING_SCHEMA
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split a batch into valid rows and invalid rows (with the reason), instead of failing.

    Row-level failures (a bad value, a duplicate id) send the row to quarantine; failures
    that concern the table itself (a missing column) cannot be fixed row by row and are
    raised.
    """
    try:
        # lazy=True collects every failure instead of stopping at the first one.
        return schema.validate(df, lazy=True), df.iloc[0:0].assign(reason="")
    except pa.errors.SchemaErrors as exc:
        # One row of failure_cases per failing (row, check): column, check, failing value.
        cases = exc.failure_cases
        # A failure without a row index concerns the table (a missing column, a wrong
        # type for a whole column): no row can be fixed alone, so stop the run.
        if cases["index"].isna().any():
            raise
        cases = cases.assign(index=cases["index"].astype(int))  # row numbers as integers
        # Build one human-readable reason per invalid row, e.g.
        # "contract: isin([...])" or "row: total_charges inconsistent with ...".
        reasons = (
            cases.assign(
                what=cases["column"].where(cases["schema_context"] == "Column", "row").fillna("row")
                + ": "
                + cases["check"].astype(str)
            )
            .groupby("index")["what"]
            .apply(lambda s: "; ".join(sorted(set(s))))
        )
        # The invalid rows, unchanged, plus a reason column for the CRM team.
        invalid = df.loc[reasons.index].assign(reason=reasons.to_numpy())
        # Validate the remaining rows again: they are now guaranteed to pass, and the
        # returned DataFrame has the coerced types of the contract.
        valid = schema.validate(df.drop(index=reasons.index), lazy=True)
        return valid, invalid
