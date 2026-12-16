# Load test of one container (2026-12-16)

Image `churn-api:local` (model v2), one uvicorn process, Docker on colima (4 vCPU),
Locust `loadtest/locustfile.py`, 25 s per level, no failure at any level.

| Users | Requests/s (all) | /predict p50 (ms) | /predict p95 (ms) | /predict p99 (ms) |
|---|---|---|---|---|
| 10 | 31.5 | 10 | 38 | 118 |
| 30 | 93.6 | 11 | 94 | 219 |
| 80 | 206.9 | 53 | 190 | 349 |
| 160 | 204.9 | 400 | 780 | 1000 |

Saturation point: about 80 users / 205 requests per second. Beyond it the throughput is
flat (one CPU core, GIL) and every extra user only adds queueing: the p50 goes from
53 ms to 400 ms. Scale with replicas before reaching ~150 requests/s per container.

## Kubernetes (kind 0.31, Kubernetes 1.37, 2026-12-16)

- Rolling update `churn-api:local` (v2) to `churn-api:v3` under in-cluster load
  (12 threads, batches of 20): first run 155 failed out of 63 710 requests (0.24 %).
  Cause: pods received SIGTERM before kube-proxy removed them from the Service. Fix: a
  `preStop` hook that waits 10 s (5 s still lost 46 requests on this laptop). After the
  fix: `ok=31674 failed=0`, answers switching from version 2 to the new run id.
- `kubectl rollout undo` brings back version 2 (checked through the Service).
- HPA under load: 2 -> 4 -> 6 replicas in about 45 s (CPU 361 % of the request at peak),
  then capped at `maxReplicas: 6` around 190 %: on one node the pods share 4 vCPUs.

## Capstone track G: `make k8s-demo` (2026-12-16, 13:28-13:39)

Registry models this time: `churn-api:v2` (v2, data-v1) then `churn-api:v3` (v3, data-v2),
in-cluster load of 240 s with 12 threads, rolling update started 20 s into the load.

- Rolling update v2 -> v3 under load: `requests ok=82358 failed=0 by model version={'2': 10166, '3': 72192}`.
- HPA: 2 -> 4 replicas (CPU 310 %), then 6 replicas 15 s later, plateau at 6 (~190 %).
- Scale-down, not checked in Lab 3.4: the load ended at 13:33:36, CPU fell to 1 % at
  13:34:36, and the HPA went back to 2 replicas at 13:39:09, i.e. after the default
  5-minute stabilization window (it avoids flapping when the load comes back).
- `kubectl rollout undo` then served `{"version":2,...}` again through the Service.
