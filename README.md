# churn-mlops

Customer churn prediction for TelcoNova, rebuilt from Kevin's notebook
(`notebooks/churn_notebook.ipynb`) as a reproducible Python package.

## Install and train

```bash
make install   # uv sync: the exact environment of uv.lock
make data      # generate the CRM export in data/raw/customers.csv
make train     # clean, split, train and evaluate (ROC AUC ~0.84)
```

Every tunable value lives in `params.yaml`; the code never changes to change the model.
