# churn-mlops

Customer churn prediction for TelcoNova, from Kevin's notebook
(`notebooks/churn_notebook.ipynb`) to a monitored, retrainable service.

**Capstone extension: track G (Kubernetes).** The API runs on a local kind cluster with
probes, a zero-downtime rolling update, a rollback and CPU autoscaling: `make k8s-demo`.
Design and trade-offs: [`DESIGN.md`](DESIGN.md). Model: [`MODEL_CARD.md`](MODEL_CARD.md).
Readiness review and AI Act assessment: [`READINESS.md`](READINESS.md).

## The life of the model, from a fresh clone

Needs `uv`, `make`, Docker (with buildx and compose), and for track G `kind` and `kubectl`.

```bash
make install                    # environment from uv.lock, pre-commit hooks
make data                       # data-v2: dvc pull, or regenerated from its seed (same md5)
make pipeline                   # prepare, train, evaluate, quality gate (ROC AUC 0.871)
make test                       # the whole test suite
make register && make promote && make export   # registry: v1 becomes @champion
make up                         # API + Prometheus + Grafana, from the exported champion
make simulate && make drift     # a normal week, a drifted week, the drift report
make down
make k8s-demo                   # track G, about 12 minutes (see below)
```

The MLflow registry lives in `mlflow.db`, which is not in Git: on a fresh clone the
registry is empty, so `make register` creates **version 1** again. On the original
machine the same model is version 3 (v1 random forest, v2 logistic regression on
data-v1, v3 logistic regression on data-v2).

Every tunable value lives in `params.yaml`; the code never changes to change the model.
Data versions are tagged in Git: `data-v1` (before the price increase) and `data-v2`.

## Where things are

| What | Where |
|---|---|
| Package: data, contract, features, training, evaluation | `src/churn/` |
| Pipeline and its lock | `dvc.yaml`, `dvc.lock`, `params.yaml` |
| Registry commands (register, promote, export, alias) | `src/churn/registry.py` |
| API (FastAPI, Prometheus metrics, shadow model) and batch scoring | `src/churn/api.py`, `src/churn/batch.py` |
| Canary router with automatic rollback | `src/churn/router.py` |
| Drift and performance report | `src/churn/monitoring.py`, results in `monitoring/DRIFT.md` |
| Monitoring stack | `docker-compose.yml`, `monitoring/` |
| Image and CI/CD | `Dockerfile`, `.github/workflows/ci.yml`, `drift-check.yml` (design) |
| Kubernetes (track G) | `k8s/`, `scripts/k8s-demo.sh`, results in `loadtest/REPORT.md` |

## Track G: Kubernetes

```bash
make k8s-demo                       # or LOAD_SECONDS=120 scripts/k8s-demo.sh for a shorter run
kind delete cluster --name churn    # clean up
```

The script creates the cluster, builds one image per model version (`churn-api:v2` from
`models/legacy`, `churn-api:v3` from `models/champion`), deploys v2 with its Service and
HPA, starts a load-generator pod inside the cluster, rolls out v3 under that load, watches
the HPA scale up, prints `requests ok=... failed=...`, then waits for the scale-down to 2
replicas. Export both models first (on a fresh clone, with a single registry version, the
script builds both images from `models/champion`):

```bash
uv run python -m churn.registry alias legacy 2
uv run python -m churn.registry export --alias legacy --out models/legacy
make export
```

Rollback: `kubectl rollout undo deployment/churn-api`.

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
