# Grafana Watchers demo — checkout payment timeouts

Can a watcher detect failed checkouts, identify payment authorization as the likely cause, and confirm recovery after a local rollback?

## 1. Set up the demo

- Keep .env out of version control and check that it is untracked before committing. Use only synthetic orders. Never log credentials, request bodies, or payment details.
- Verify the Grafana URL, service account read access to Mimir, Loki and Tempo, and OTLP ingest permissions separately. Confirm the interactive Grafana user can create and calibrate Watchers and launch investigations.
- Run a Python FastAPI app with Uvicorn on localhost. POST /checkout calls simulated inventory, payment and order functions. GET /health stays healthy even during payment failures. Use make incident to launch a temporary worker.
- Run a separate Python traffic generator at two checkouts per second with a bounded runtime. Use make start, make load, make incident and make stop.

## 2. Establish healthy behavior

Use a five-minute window with at least 100 completed checkouts. Target less than 1% failed checkouts and p95 duration below 500 ms. Treat missing traffic as inconclusive. Limit demo traffic to one minute per run. Review sample size before calibration.

Export all three signals directly with the Python OpenTelemetry SDK using the existing OTEL_EXPORTER_OTLP_* settings. Give the app only the exporter settings it needs. Set service.name=checkout-demo and deployment.environment.name=local.

| Destination | Evidence to verify in Grafana Explore |
| --- | --- |
| Mimir | Completed checkout counter by outcome, checkout duration histogram in seconds, payment timeout counter |
| Loki | Structured checkout results and payment_timeout events with trace ID |
| Tempo | Request trace with inventory.reserve, payment.authorize and order.create child spans on success |

Check actual exported names, labels and histogram buckets before building queries. Follow one log trace ID into Tempo. Keep unique IDs out of metric labels. Build a small dashboard for throughput, failure percentage, p95 and timeouts.

## 3. Configure one watcher

In Grafana Assistant, create **Checkout payment reliability**. Select the three verified data sources. Start with the default ten-minute schedule. Review the usage estimate. Use this context:

> Watch checkout-demo in the local environment. Evaluate the last five minutes. Flag checkout failures above 5% as critical and p95 above one second as warning when at least 100 checkouts completed. Report low volume or missing data separately. Compare failures with payment timeouts and slow or failed payment.authorize spans. Check inventory latency as an alternative cause. Explain the impact, cite supporting evidence and recommend a reversible next step.

Review calibrated thresholds, query windows and service filters. Preview each check and verify the denominator includes both successes and failures. Successful calibration starts monitoring. Confirm a healthy run before injection. Enable automatic investigation for critical findings if available and permitted, otherwise start it manually from the finding. Keep remediation manual.

## 4. Run the incident and recover

| Step | Action | Expected evidence |
| --- | --- | --- |
| Inject | Delay every fifth simulated payment beyond a two-second timeout. Return HTTP 504 and skip order creation for those requests. | About 20% failures, p95 near two seconds, normal inventory spans |
| Observe | Time the 30-second burst to fall inside the next evaluation window. | Watcher identifies checkout impact. Record its verdict, evidence and detection time. |
| Investigate | Compare a failed trace with a successful one and check timeout logs against the fault start time. | Delay is isolated to payment authorization. If evidence disagrees, inspect query scope, export lag and other spans before attributing cause. |
| Recover | Let the incident worker exit and run make load again. | No new payment timeouts, successful order creation, failure rate and p95 back within target |
| Verify | Verify a fresh healthy window after the incident expires. | Record recovery time and watcher status separately. Alert resolution may lag. |

## 5. Close out

Save a short incident timeline with dashboard, trace and watcher links, the suggested remediation, actual action and measured outcome. Pause the watcher and stop local traffic and services after the demo. If detection failed, document the missed signal, revise checks and repeat the same fault.

Reference — [Grafana Cloud Watchers guide](https://grafana.com/docs/grafana-cloud/platform/grafana-assistant/platform/watchers/)
