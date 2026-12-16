"""Stage 1 of the pipeline: validate the raw data, clean it and split it.

python -m churn.prepare
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from churn.config import load_params
from churn.schema import RAW_SCHEMA


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Drop duplicate customers (the same id exported twice by the CRM).

    Missing ``total_charges`` are *not* filled here: that rule lives in the model
    pipeline (features.RatioFeatures) so that serving applies it too.
    """
    # Keeping duplicates would put the same customer in train and test: the test metrics
    # would be optimistic (leakage). keep="first" is the pandas default.
    return df.drop_duplicates(subset="customer_id").reset_index(drop=True)


def split(df: pd.DataFrame, test_size: float, seed: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Stratified split: train and test keep the same churn rate."""
    # random_state makes the split reproducible; stratify keeps 27 % of churners on both
    # sides, so that a lucky split cannot flatter the test metrics.
    return train_test_split(df, test_size=test_size, random_state=seed, stratify=df["churn"])


def main() -> None:
    # Every path and value comes from params.yaml, never from the code.
    params = load_params()
    raw = pd.read_csv(params["data"]["raw_path"])  # data/raw/customers.csv, tracked by DVC
    # Training fails fast: any invalid row stops the pipeline (scoring quarantines
    # instead, see batch.py). lazy=True reports every problem of the file at once.
    df = RAW_SCHEMA.validate(clean(raw), lazy=True)
    train, test = split(df, params["data"]["test_size"], params["seed"])  # 80 % / 20 %, seeded

    # These two files are the declared outputs of the "prepare" stage in dvc.yaml.
    out = Path(params["data"]["processed_dir"])
    out.mkdir(parents=True, exist_ok=True)
    train.to_csv(out / "train.csv", index=False)  # index=False: no spurious column
    test.to_csv(out / "test.csv", index=False)
    # One summary line: what DVC and CI show in their logs.
    print(f"prepare: {len(raw)} raw rows, train {len(train)}, test {len(test)}")


if __name__ == "__main__":
    main()
