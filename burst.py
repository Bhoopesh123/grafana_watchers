"""Send checkout traffic for 30 seconds without changing the fault setting."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import requests

BASE = "http://127.0.0.1:8765"


def send():
    response = requests.post(BASE + "/checkout", timeout=6)
    return response.status_code, response.headers.get("X-Trace-ID")


if __name__ == "__main__":
    print(requests.get(BASE + "/fault-status", timeout=3).json(), flush=True)
    with ThreadPoolExecutor(max_workers=15) as pool:
        start = monotonic()
        jobs = []
        for i in range(150):
            sleep(max(0, start + i / 5 - monotonic()))
            jobs.append(pool.submit(send))
    results = [job.result() for job in jobs]
    print(Counter(status for status, _ in results))
    print("Example timeout", next((tid for status, tid in results if status == 504), None))
    print(requests.get(BASE + "/fault-status", timeout=3).json())
