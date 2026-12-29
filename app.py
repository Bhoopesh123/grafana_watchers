import asyncio
import os
import random
import time
from contextlib import asynccontextmanager

from dotenv import dotenv_values
from pathlib import Path
from itertools import count
from typing import Literal
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StrictInt
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

@asynccontextmanager
async def lifespan(app):
    config = dotenv_values(".env")
    for suffix in ("ENDPOINT", "HEADERS", "PROTOCOL"):
        key = "OTEL_EXPORTER_OTLP_" + suffix
        os.environ[key] = config[key].replace("Basic ", "Basic%20")
    if os.environ["OTEL_EXPORTER_OTLP_PROTOCOL"] != "http/protobuf":
        raise ValueError("Expected OTLP over HTTP/protobuf")
    resource = Resource.create({"service.name":"checkout-demo", "deployment.environment.name":"local"})
    traces = TracerProvider(resource=resource)
    traces.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    logs = LoggerProvider(resource=resource)
    logs.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    metrics = MeterProvider(resource=resource, metric_readers=[
        PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=10000)])
    app.state.tracer = traces.get_tracer("checkout")
    app.state.logger = logs.get_logger("checkout")
    meter = metrics.get_meter("checkout")
    app.state.count = meter.create_counter("checkout_requests")
    app.state.timeouts = meter.create_counter("checkout_payment_timeouts")
    for trigger in ("test_timeout", "fault"):
        app.state.timeouts.add(0, {"simulated": "true", "trigger": trigger})
    for outcome in ("success", "error"):
        app.state.count.add(0, {"outcome": outcome})
    app.state.metrics = metrics
    app.state.attempts = count(1)
    app.state.duration = meter.create_histogram("checkout_duration", unit="s",
        explicit_bucket_boundaries_advisory=[.05,.1,.15,.2,.25,.3,.4,.5,1,2,3,5])
    try:
        yield
    finally:
        for provider in (metrics, logs, traces):
            provider.shutdown()

app = FastAPI(lifespan=lifespan)

FAULT = Path(__file__).resolve().parent / ".run" / "payment_fault"


@app.get("/fault-status")
async def fault_status():
    return {"payment_fault": FAULT.exists()}


@app.get("/health")
async def health():
    return {"status":"ok"}

CATALOG = {
    "lamp": ("Arc table lamp", 89),
    "radio": ("Wave radio", 65),
    "mug": ("Loop mug", 24),
    "clock": ("Tick desk clock", 42),
    "pad": ("Grid notebook", 18),
    "vase": ("Forma vase", 48),
}


class Purchase(BaseModel):
    items: dict[str, StrictInt] = Field(min_length=1, max_length=len(CATALOG))
    payment: Literal["card", "wallet", "test_timeout"]


@app.get("/", include_in_schema=False)
async def storefront():
    return FileResponse(Path(__file__).with_name("store.html"))


@app.get("/products")
async def products():
    return CATALOG


@app.post("/checkout")
async def checkout(purchase: Purchase | None = None):
    items = purchase.items if purchase else {"mug": 1}
    if any(k not in CATALOG or not 1 <= n <= 99 for k, n in items.items()):
        raise HTTPException(422, "Invalid cart")
    total = sum(CATALOG[k][1] * n for k, n in items.items())
    state = app.state
    test_timeout = purchase is not None and purchase.payment == "test_timeout"
    timeout = test_timeout or (FAULT.exists() and next(state.attempts) % 5 == 0)
    start = time.monotonic()
    with state.tracer.start_as_current_span("POST /checkout", kind=trace.SpanKind.SERVER,
            attributes={"http.request.method":"POST","http.route":"/checkout"}) as span:
        tid = format(span.get_span_context().trace_id, "032x")
        outcome = "error"
        try:
            for name, delay in [("inventory.reserve", .035), ("payment.authorize", .09), ("order.create", .025)]:
                with state.tracer.start_as_current_span(name) as step:
                    if name == "payment.authorize":
                        step.set_attribute("payment.method", purchase.payment if purchase else "synthetic")
                        step.set_attribute("payment.simulated", True)
                        step.set_attribute("payment.amount_usd", total)
                        if timeout:
                            await asyncio.sleep(2)
                            raise TimeoutError("Simulated payment gateway timeout")
                    await asyncio.sleep(random.uniform(delay/2, delay*1.5))
            outcome = "success"
            return {"status":"confirmed", "trace_id":tid, "total_usd":total}
        except TimeoutError:
            state.timeouts.add(1, {"simulated": "true", "trigger": "test_timeout" if test_timeout else "fault"})
            span.set_status(trace.StatusCode.ERROR, "Payment gateway timeout")
            state.logger.emit(body="payment_timeout", severity_text="ERROR",
                              attributes={"checkout_trace_id":tid, "simulated":True})
            raise HTTPException(504, "Payment gateway timeout", headers={"X-Trace-ID":tid})
        finally:
            elapsed = time.monotonic() - start
            span.set_attribute("http.response.status_code", 200 if outcome=="success" else (504 if timeout else 500))
            state.count.add(1, {"outcome":outcome})
            state.duration.record(elapsed)
            state.logger.emit(body="checkout_completed", attributes={
                "outcome":outcome, "duration_ms":round(elapsed*1000), "checkout_trace_id":tid})
