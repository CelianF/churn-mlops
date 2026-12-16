# Design note: churn-mlops

## 1. Architecture

```mermaid
flowchart LR
    CRM[(CRM export<br/>DVC data-v1, data-v2)] --> PIPE[DVC pipeline<br/>prepare, train, evaluate<br/>quality gate]
    PIPE --> MLF[MLflow runs<br/>and registry<br/>@champion / @challenger]
    MLF -->|export| IMG[Image per model version<br/>multi-stage, non-root]
    CI[GitHub Actions<br/>lint, tests, repro, image] --> IMG
    IMG --> K8S[kind: Deployment 2..6 pods<br/>Service, HPA, probes]
    IMG --> API[Compose: FastAPI<br/>+ shadow model]
    ROUTER[Canary router<br/>sticky, auto-rollback] --> API
    API --> PROM[Prometheus<br/>alerts, recording rules] --> GRAF[Grafana]
    API -->|prediction log<br/>+ labels a month later| DRIFT[Drift report<br/>PSI, domain classifier,<br/>real ROC AUC]
    DRIFT -->|retrain recommended| CRM
```

The loop was run once for real: `ChurnRateShift` fired on drifted traffic, the drift report
recommended retraining (ROC AUC 0.857 → 0.796 on the week after the price increase),
`data-v2` was versioned, version 3 was trained, promoted on that same labelled week
(0.894 vs 0.796, bootstrap +0.098 [+0.062, +0.137]) and served; the report is now clean.

## 2. Decisions

| Decision | Alternatives considered | Why this one, and the cost we accept |
|---|---|---|
| Bake the model into the image, one image tag per model version | load it from the registry at startup | the image is the unit that is tested, scanned and rolled back: `kubectl rollout undo` or the previous tag restores code **and** model together, and pods start without registry access. Cost: a rebuild per model (14 s with the layer cache) and 730 MB images |
| Promote on the most recent labelled week, with a paired bootstrap | compare the offline test scores; promote on any gain | v2 and v3 were tested on different data (0.857 vs 0.871), which compares nothing; scoring both on the same customers isolates the model. The bootstrap refused a +0.000 gain in Lab 2.4 and accepted +0.098 here. Cost: we need labels, which arrive a month late |
| Retrain trigger: drift report + real performance, decided by a human | retrain on a fixed schedule; retrain automatically on any PSI alarm | week 9 shows PSI alone misses a 0.09 AUC drop (1 feature of 7 flagged) while the domain classifier (0.689) and the labels catch it; a retrain on every alarm would also deploy on harmless shifts. Cost: a person must read the report (the `drift-check.yml` design opens an issue) |
| `preStop` sleep of 10 s on the pods | no hook; a 5 s hook | without it a rolling update lost 0.24 % of requests (SIGTERM before kube-proxy removed the pod); 5 s still lost 46. Cost: each rollout step takes 10 s longer |
| Decision threshold 0.5 | a threshold from costs and capacity (track A) | kept simple because the API returns probabilities and the call list is ranked by them; the business report (Lab 2.3) shows the team's capacity (60 calls per 1 000 customers) binds before the threshold does |

## 3. Extension: track G (Kubernetes)

- **Need**: "IT runs everything on Kubernetes": the API must update and scale without
  dropping a request.
- **Solution**: `k8s/` (Deployment with readiness/liveness probes, resources, non-root and
  read-only root filesystem, `maxUnavailable: 0`, `preStop`; Service; HPA 2..6 replicas at
  70 % CPU) and `scripts/k8s-demo.sh` (`make k8s-demo`), which replays the whole scenario on
  kind: deploy v2, roll out v3 under in-cluster load, scale up, scale back down.
- **How we tested it**: an in-cluster load generator (`loadtest/incluster.py`, a pod calling
  the Service, because `kubectl port-forward` pins one pod and hides both the rollout and the
  scaling); success criterion `failed=0` during the rollout, and the answers switching from
  model version 2 to 3. Last run: `ok=82358 failed=0` (10 166 answers from v2, 72 192 from
  v3), HPA 2 → 6 replicas within 15 s, back to 2 replicas 5.5 min after the load (the default
  stabilization window), and `kubectl rollout undo` serving version 2 again. Details:
  `loadtest/REPORT.md`.
- **Limits**: one kind node on a laptop, so pods share 4 vCPUs and the HPA plateaus at its
  6-replica ceiling; CPU is a proxy for load (requests per second would need a custom
  metrics adapter); images are loaded with `kind load`, not pulled from a registry; no
  PodDisruptionBudget, no ingress, no TLS.

## 4. Risks and next steps

- CI/CD has never run on GitHub: first push, branch protection, a published image per model
  version on ghcr.io, and the cluster pulling from it.
- Alerts reach nobody: add Alertmanager with an on-call route; alert on
  `churn_router_rollbacks_total` too.
- Schedule the drift check (`drift-check.yml`) with credentials for the registry and the
  labelled data; keep the human approval before promotion.
- Fairness only checked on the test set (seniors 0.880 vs 0.870): add the slice metrics to
  the weekly drift report.
- With one more week: a PodDisruptionBudget, scaling on requests per second, and a canary
  through the router on the cluster (two Deployments behind it) instead of a plain rolling
  update.
