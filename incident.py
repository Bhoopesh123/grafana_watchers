"""Isolated loopback worker sharing the checkout-demo telemetry identity."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Thread
import time
import requests
import uvicorn
from app import app

url = "http://127.0.0.1:8766/checkout"

def send(i):
    method = "test_timeout" if i % 5 == 0 else "card"
    r = requests.post(url, json={"items":{"lamp":1},"payment":method},timeout=6)
    return r.status_code, r.headers.get("X-Trace-ID")

if __name__ == "__main__":
    server = uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=8766,access_log=False))
    thread = Thread(target=server.run)
    thread.start()
    try:
        while not server.started:
            if not thread.is_alive():
                raise RuntimeError("Worker startup failed")
            time.sleep(.1)
        app.state.metrics.force_flush()
        print(datetime.now(timezone.utc), flush=True)
        with ThreadPoolExecutor(max_workers=12) as pool:
            start = time.monotonic()
            batch = []
            for i in range(140):
                time.sleep(max(0,start+i*.2-time.monotonic()))
                batch.append(pool.submit(send,i))
        results = [f.result() for f in batch]
        print(Counter(code for code,_ in results))
        print("Example timeout",results[0],datetime.now(timezone.utc))
    finally:
        server.should_exit = True
        thread.join()
    print("Storefront checkout",requests.post(url.replace("8766","8765"),timeout=5).status_code)
