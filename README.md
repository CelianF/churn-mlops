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

## Serving image and supply chain

```bash
make export        # @champion from the MLflow registry to models/champion/
make docker-build  # multi-stage, non-root image churn-api:local
make docker-run    # http://localhost:8000/docs
```

Audit of 2026-12-16: `pip-audit` finds no known vulnerability in the runtime
dependencies. Trivy reports 9 HIGH vulnerabilities in Debian packages of the base image
`python:3.12-slim` (glibc, OpenSSL, zstd), all fixed upstream but not yet in the official
image. Accepted risk, recorded here: the image is rebuilt every week with
`docker build --pull` until the base image catches up.
