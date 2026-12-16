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
