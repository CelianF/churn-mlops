"""Tests of the data generator and of the data contract (pandera schema)."""

import numpy as np
import pandas as pd
import pandera.errors
import pytest

from churn.data import generate_customers
from churn.prepare import clean, split
from churn.schema import RAW_SCHEMA

# --- The generator: the stand-in for the CRM export must itself be reliable ----------


def test_generator_is_deterministic():
    # Same seed, same data: every number of the course can be reproduced.
    assert generate_customers(200, seed=3).equals(generate_customers(200, seed=3))


def test_cleaned_data_respects_the_contract(customers):
    # The happy path: once duplicates are removed, a normal export is valid.
    RAW_SCHEMA.validate(clean(customers))


def test_raw_export_contains_duplicates_and_missing_totals(customers):
    # The defects announced in the case study really are in the data...
    assert customers["customer_id"].duplicated().any()
    assert customers["total_charges"].isna().any()
    # ...and a missing total only happens for new customers (tenure 0), never at random.
    assert (customers.loc[customers["total_charges"].isna(), "tenure_months"] == 0).all()


def test_duplicated_ids_break_the_contract(customers):
    # Without cleaning, the uniqueness rule of customer_id must fire.
    with pytest.raises(pandera.errors.SchemaError):
        RAW_SCHEMA.validate(customers)


def test_churn_rate_is_realistic(customers):
    # A wide band on purpose: it catches a broken generator, not normal randomness.
    assert 0.15 < customers["churn"].mean() < 0.40


def test_drift_raises_prices():
    # drift=1.0 is the price increase of Day 4: bills must clearly go up.
    normal = generate_customers(2000, seed=5, drift=0.0)
    drifted = generate_customers(2000, seed=5, drift=1.0)
    assert drifted["monthly_charges"].mean() > normal["monthly_charges"].mean() + 10


# --- The contract: each rule is tested by breaking exactly one value ------------------


# parametrize: one test function, four test cases, each reported separately by pytest.
@pytest.mark.parametrize(
    "column, bad_value",
    [("tenure_months", -1), ("contract", "weekly"), ("is_senior", 2), ("monthly_charges", -5.0)],
)
def test_schema_rejects_invalid_values(customers, column, bad_value):
    broken = clean(customers).head(10).copy()  # a copy: never modify a shared fixture
    broken[column] = broken[column].astype(object)  # lets a string enter a numeric column
    broken.loc[0, column] = bad_value
    with pytest.raises(pandera.errors.SchemaError):
        RAW_SCHEMA.validate(broken)


def test_schema_rejects_inconsistent_total_charges(customers):
    # A total far above tenure x monthly charges: the cross-column rule must fire.
    broken = clean(customers).head(10).copy()
    broken.loc[0, "total_charges"] = broken.loc[0, "monthly_charges"] * 100 + 1000
    with pytest.raises(pandera.errors.SchemaError):
        RAW_SCHEMA.validate(broken)


# --- Preparation: cleaning and splitting -----------------------------------------------


def test_clean_removes_duplicate_customers(customers):
    unique = clean(customers).head(50)
    doubled = pd.concat([unique, unique.head(5)])  # 5 customers exported twice
    assert len(clean(doubled)) == 50


def test_split_is_stratified(customers):
    train, test = split(clean(customers), test_size=0.2, seed=0)
    assert len(test) == 600  # 20 % of the 3 000 unique customers
    # Stratified: the churn rate is the same on both sides, to the percent.
    assert abs(train["churn"].mean() - test["churn"].mean()) < 0.01
    # No customer in both sets: the evaluation is not optimistic (no leakage).
    assert set(train["customer_id"]).isdisjoint(test["customer_id"])


# --- Scoring time: quarantine and batch-level checks ----------------------------------


def test_quarantine_keeps_good_rows_and_explains_bad_ones(customers):
    from churn.features import FEATURES
    from churn.schema import quarantine

    batch = clean(customers).head(200)[["customer_id", *FEATURES]].copy()
    batch["contract"] = batch["contract"].astype(object)
    batch.loc[3, "contract"] = "weekly"  # unknown category
    batch.loc[7, "tenure_months"] = -1  # out of range
    valid, invalid = quarantine(batch)
    # The 198 good rows are still scored; only the 2 bad ones are set aside...
    assert len(valid) == 198 and sorted(invalid.index) == [3, 7]
    # ...each with a reason that names the column, so the producer can fix the source.
    assert "contract" in invalid.loc[3, "reason"]
    assert "tenure_months" in invalid.loc[7, "reason"]


def test_a_missing_column_cannot_be_quarantined(customers):
    from churn.features import FEATURES
    from churn.schema import quarantine

    # A missing column is a problem of the file, not of a row: the run must stop.
    batch = clean(customers).head(50)[["customer_id", *FEATURES]].drop(columns="contract")
    with pytest.raises(pandera.errors.SchemaErrors):
        quarantine(batch)


def test_batch_checks_reject_a_truncated_export(customers):
    from churn.schema import BatchError, check_batch

    check_batch(customers)  # a normal export passes without raising
    with pytest.raises(BatchError, match="rows"):  # match: the message explains the cause
        check_batch(customers.head(10))
    emptied = customers.assign(support_calls=np.nan)  # a column lost upstream
    with pytest.raises(BatchError, match="too empty"):
        check_batch(emptied)


def test_schema_rejects_an_unexpected_column(customers):
    # strict=True in the schema: a column nobody declared is an error.
    extended = clean(customers).head(10).assign(discount=0.1)
    # Recent pandera versions report a schema-level failure as SchemaErrors.
    with pytest.raises((pandera.errors.SchemaError, pandera.errors.SchemaErrors)):
        RAW_SCHEMA.validate(extended)
