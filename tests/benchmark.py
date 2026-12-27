"""Measure end-to-end HEAD latency on a controlled local test link."""

import argparse
import platform
import re
import time
from concurrent.futures import ThreadPoolExecutor
import httpx

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("code")
    parser.add_argument("--clients", type=int, default=10)
    parser.add_argument("--requests", type=int, default=500)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{3,64}", args.code):
        parser.error("Invalid code")

    def run(_):
        start = time.perf_counter()
        response = client.head("/" + args.code)
        if response.status_code != 302:
            raise RuntimeError(f"Unexpected status {response.status_code}")
        return 1000 * (time.perf_counter() - start)

    with (
        httpx.Client(
            base_url="http://localhost:8000", follow_redirects=False
        ) as client,
        ThreadPoolExecutor(max_workers=args.clients) as pool,
    ):
        run(None)
        start = time.perf_counter()
        latency = sorted(pool.map(run, range(args.requests)))
        elapsed = time.perf_counter() - start
    print(platform.platform(), args.clients, "clients", args.requests, "HEAD requests")
    print(
        {
            f"p{p}_ms": round(latency[int((len(latency) - 1) * p / 100)], 2)
            for p in (50, 95, 99)
        },
        round(args.requests / elapsed, 1),
        "req/s",
    )
