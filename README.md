# Grafana Watchers · Checkout demo

Run a small FastAPI store, trigger a payment outage, and use Grafana Cloud to find the failed payment span. The store sells six illustrated desk accessories. Orders and payments are simulated.

![Still Supply storefront with a lamp and mug in the cart](docs/storefront.png)

## Quick start

Use Python 3.14, Git, Make and curl on Linux or WSL. The tests use in-memory exporters and run without Grafana credentials.

```bash
git clone https://github.com/Bhoopesh123/grafana_watchers.git
cd grafana_watchers
make install
make test
cp .env.example .env
```

Edit the new `.env` before starting the app. Keep it local. If you already have one, preserve it.

| Setting | What to supply |
| --- | --- |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Grafana Cloud OTLP base URL ending in `/otlp` |
| `OTEL_EXPORTER_OTLP_HEADERS` | Generated authorization header for metrics, logs and traces ingestion |
| `OTEL_EXPORTER_OTLP_PROTOCOL` | `http/protobuf` |
| `GRAFANA_URL` | Your Grafana stack URL |
| `GRAFANA_SERVICE_ACCOUNT_TOKEN` | Grafana service account token for listing and querying data sources and reading and creating dashboards |
| `MIMIR_UID`, `LOKI_UID`, `TEMPO_UID` | Leave blank to match unique names ending in `-prom`, `-logs` and `-traces`. Set explicitly if discovery fails. |

Only the OTLP settings are required for the app itself. Telemetry ingestion and Watcher runs can incur usage charges.

```bash
make start
make dashboard
```

Open the [storefront](http://127.0.0.1:8765/), add a product, and pay with either test method. Copy the receipt's trace ID into Tempo Explore. The [API docs](http://127.0.0.1:8765/docs) also let you try individual requests.

## Follow one checkout

```mermaid
flowchart LR
    Store[Storefront or generator] --> API[FastAPI checkout]
    API --> Inventory --> Payment --> Order
    API -->|OTLP over HTTP| Cloud[Grafana Cloud]
    Cloud --> M[Mimir metrics]
    Cloud --> L[Loki logs]
    Cloud --> T[Tempo traces]
    M --> W[Grafana Watcher]
    L --> W
    T --> W
```

The service name is `checkout-demo` and the environment is `local`. The eight-panel dashboard shows throughput, failure rate, p95 latency, payment timeouts and recent checkout logs. Running `make dashboard` again prints the existing dashboard URL and preserves edits.

## Run the Watcher exercise

1. **Establish a baseline.** Run `make load` with the server running. It sends about two requests per second for one minute in the background. After it finishes, allow 10–20 seconds for ingestion and run `make verify`. This checks the five-minute metrics and follows a recent checkout from Loki to Tempo.
2. **Configure the Watcher in Grafana Assistant.** Select the stack's metrics, logs and traces data sources. Use the prompt below, review the generated checks, and confirm healthy readings. The repository leaves Watcher creation and notifications under your control.
3. **Trigger the incident.** Run `make incident` shortly before a scheduled evaluation. A temporary worker on port 8766 sends 140 requests over about 30 seconds. Every fifth payment waits two seconds and returns HTTP 504. The main store remains available on port 8765. Include both instances in the Watcher's service filter.
4. **Investigate.** Look for `payment_timeout` in Loki. Search Tempo for the example trace ID printed by the command. A failed trace should show a successful `inventory.reserve`, an errored `payment.authorize` and no `order.create`.
5. **Verify recovery.** The worker stops automatically and checks the main store once. Once the incident has aged out of the five-minute window, run `make load` again and repeat verification. Review the next Watcher verdict, then run `make stop`. Pause the Watcher separately in Grafana when finished.

### Suggested Watcher prompt

> Monitor checkout-demo in the local environment across all instances. Evaluate the last five minutes. With at least 100 completed requests, flag failure rates above 5% as critical and p95 latency above one second as warning. Report low traffic separately. Correlate failed requests with payment_timeout logs and payment.authorize spans. Compare inventory latency, cite a trace ID and suggest a reversible remediation.

A scheduled Watcher can miss a short incident if the evaluation window excludes it. The incident batch contains exactly 28 intended failures. Rolling Grafana estimates can differ because they include other traffic and extrapolate between samples.

| Healthy baseline | Expected value |
| --- | --- |
| Estimated completions in five minutes | At least 100 |
| Failure rate | Below 1% |
| P95 duration | Below 500 ms |
| Payment timeouts | Zero |

Every payment timeout in this demo is simulated. `checkout_payment_timeouts_total` carries `simulated="true"` and a `trigger` label (`test_timeout` or `fault`). To count only real timeouts, query `checkout_payment_timeouts_total{simulated!="true"}`.

## Troubleshooting

- **Missing telemetry** — Check `.run/app.log` for exporter errors and `.run/load.log` for HTTP results. Verify the ingest credentials separately from the Grafana service account.
- **Port in use** — Run `make stop` for a previous demo before starting another. Keep the demo bound to loopback.
- **One-command baseline** — From a stopped state, `make demo` runs the server and generator together for one minute, then stops both. Use `make start` for interactive shopping.

See the [exercise plan](PLAN.md) and [Grafana Watchers guide](https://grafana.com/docs/grafana-cloud/platform/grafana-assistant/platform/watchers/).

## Persistent payment fault

Run `make fault` to make every fifth checkout on the main storefront time out with HTTP 504, including manual purchases. Run `make burst` for 30 seconds of traffic at five requests per second. In-flight requests can finish after the burst. The fault survives traffic ending and server restarts. Check [fault status](http://127.0.0.1:8765/fault-status) and run `make recover` to disable it without restarting. Use recovery before baseline checks or the separate isolated incident exercise.
