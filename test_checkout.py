import unittest
from unittest.mock import patch
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk._logs.export import InMemoryLogRecordExporter

import app


class CheckoutTest(unittest.IsolatedAsyncioTestCase):
    async def test_checkout_signals(self):
        spans = InMemorySpanExporter()
        logs = InMemoryLogRecordExporter()
        metrics = InMemoryMetricReader()
        config = {
            "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost",
            "OTEL_EXPORTER_OTLP_HEADERS": "test=value",
            "OTEL_EXPORTER_OTLP_PROTOCOL": "http/protobuf",
        }
        with patch.multiple(app, dotenv_values=lambda _: config,
                            OTLPSpanExporter=lambda: spans,
                            OTLPLogExporter=lambda: logs,
                            OTLPMetricExporter=lambda: None,
                            PeriodicExportingMetricReader=lambda *a, **kw: metrics), patch.dict(app.os.environ):
            async with app.lifespan(app.app):
                self.assertEqual(await app.health(), {"status":"ok"})
                result = await app.checkout()
                self.assertEqual(result["status"], "confirmed")
                tid = int(result["trace_id"], 16)
                data = metrics.get_metrics_data()
                instruments = {m.name:m.data.data_points for m in
                               data.resource_metrics[0].scope_metrics[0].metrics}
                self.assertEqual(instruments["checkout_requests"][0].value, 1)
                self.assertEqual(instruments["checkout_duration"][0].count, 1)
                points = instruments["checkout_payment_timeouts"]
                self.assertEqual({p.attributes["trigger"] for p in points}, {"test_timeout", "fault"})
                for point in points:
                    self.assertEqual(point.value, 0)
                    self.assertEqual(point.attributes["simulated"], "true")
                with self.assertRaises(app.HTTPException) as caught:
                    await app.checkout(app.Purchase(items={"mug": 1}, payment="test_timeout"))
                self.assertEqual(caught.exception.status_code, 504)
                data = metrics.get_metrics_data()
                points = {m.name:m.data.data_points for m in
                          data.resource_metrics[0].scope_metrics[0].metrics}["checkout_payment_timeouts"]
                timed_out = [p for p in points if p.value == 1]
                self.assertEqual(len(timed_out), 1)
                self.assertEqual(dict(timed_out[0].attributes), {"simulated": "true", "trigger": "test_timeout"})
        finished = spans.get_finished_spans()[:4]
        self.assertEqual([s.name for s in finished], [
            "inventory.reserve", "payment.authorize", "order.create", "POST /checkout"])
        for child in finished[:-1]:
            self.assertEqual(child.parent.span_id, finished[-1].context.span_id)
        self.assertEqual(finished[-1].context.trace_id, tid)
        self.assertEqual(logs.get_finished_logs()[0].log_record.trace_id, tid)

    async def test_reject_invalid_cart(self):
        for items in ({"unknown": 1}, {"mug": 0}, {"lamp": 100}):
            with self.assertRaises(app.HTTPException) as caught:
                await app.checkout(app.Purchase(items=items, payment="card"))
            self.assertEqual(caught.exception.status_code, 422)

    async def test_persistent_fault_switch(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path

        with TemporaryDirectory() as directory:
            flag = Path(directory) / "payment_fault"
            with patch.object(app, "FAULT", flag):
                self.assertFalse((await app.fault_status())["payment_fault"])
                flag.touch()
                self.assertTrue((await app.fault_status())["payment_fault"])
                flag.unlink()
                self.assertFalse((await app.fault_status())["payment_fault"])
