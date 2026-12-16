# Shortcuts shared by the whole team. "make help" lists them.
# Recipe lines MUST start with a tab character, not spaces.
.DEFAULT_GOAL := help

help: ## List the available commands
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-12s %s\n", $$1, $$2}'

install: ## Create the virtual environment with every dependency
	uv sync --extra train
	uv run pre-commit install

# The current data version is data-v2 (after the price increase). The DVC remote is a
# local folder: on another machine the pull fails and the export is regenerated from its
# seed, which gives the same file (same md5 as data/raw/customers.csv.dvc).
data: ## Get data-v2: dvc pull, or regenerate it from its seed
	uv run dvc pull data/raw/customers.csv.dvc || \
	uv run python -m churn.data --n 5000 --seed 2026 --drift 1.0 --out data/raw/customers.csv

data-v1: ## Regenerate data-v1 (before the price increase), for comparisons
	uv run python -m churn.data --n 5000 --seed 42 --out data/raw/customers.csv

pipeline: ## Run the DVC pipeline: prepare, train and evaluate
	uv run dvc repro
	uv run dvc metrics show

mlflow-ui: ## Open the MLflow UI on http://localhost:5000
	uv run mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5000

tune: ## Hyperparameter search with Optuna (20 trials)
	uv run python -m churn.tune --trials 20

# The life of a model: register (challenger), promote (champion), export (serving).
register: ## Register the last trained model as @challenger
	uv run python -m churn.registry register

promote: ## Promote @challenger to @champion if it is better
	uv run python -m churn.registry promote

export: ## Export @champion to models/champion for the serving image
	@# --alias: which version to export; --out: the folder the serving image copies.
	uv run python -m churn.registry export --alias champion --out models/champion

serve: ## Run the API locally with auto-reload on http://localhost:8000/docs
	MODEL_PATH=models/champion/model.joblib PREDICTION_LOG=logs/predictions.jsonl \
	uv run uvicorn churn.api:app --reload --port 8000

# The tag "local" is the one the Kubernetes manifests use (Lab 3.4).
docker-build: ## Build the serving image with the champion model
	docker build --build-arg MODEL_DIR=models/champion -t churn-api:local .

docker-run: ## Run the serving image on port 8000
	docker run --rm -p 8000:8000 churn-api:local

# logs/ must exist before the bind mount of docker-compose.yml.
up: ## Start API + Prometheus + Grafana
	mkdir -p logs
	docker compose up --build -d   # rebuild the API image if needed, run in the background

down: ## Stop the stack
	docker compose down            # stop and remove the containers (the data of logs/ stays)

simulate: ## Send a normal week (seed 7) and a drifted week (seed 8) to the API
	uv run python -m churn.simulate --n 600 --drift 0.0 --seed 7
	uv run python -m churn.simulate --n 600 --drift 1.0 --seed 8

drift: ## Drift and performance report on the drifted week (after make simulate)
	uv run python -m churn.monitoring --current data/production/labeled_8.csv \
		--model models/champion/model.joblib --multivariate --out reports/drift-week8.json

k8s-demo: ## Capstone track G: kind cluster, rolling update under load, autoscaling
	scripts/k8s-demo.sh

# lint only reports; format fixes what can be fixed automatically.
lint: ## Check style and common bugs
	uv run ruff check .
	uv run ruff format --check .   # --check: list the files to reformat, change nothing

format: ## Fix style automatically
	uv run ruff check --fix .      # --fix: apply the safe fixes (import order...)
	uv run ruff format .           # rewrite the layout of every file

test: ## Run the test suite
	uv run pytest                  # the configuration is in pyproject.toml

# These targets are commands, not files: always run them.
.PHONY: help install data data-v1 pipeline mlflow-ui tune register promote export serve docker-build docker-run up down simulate drift k8s-demo lint format test
