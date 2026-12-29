import sys
import time
import requests

with requests.Session() as client:
    deadline = time.monotonic() + 60 * int(sys.argv[1])
    while time.monotonic() < deadline:
        start = time.monotonic()
        r = client.post("http://127.0.0.1:8765/checkout", timeout=5)
        print(r.status_code, r.json()["trace_id"] if r.ok else "error", flush=True)
        time.sleep(max(0, .5-time.monotonic()+start))
