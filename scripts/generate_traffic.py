"""Sends REAL requests to the order-service so the dashboards fill with real telemetry.
Each POST /orders fans out to user-service and payment-service (distributed trace).

Usage:  python scripts/generate_traffic.py --count 300 --delay 0.2
"""
import argparse
import random
import time

import httpx


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8002")
    ap.add_argument("--count", type=int, default=200)
    ap.add_argument("--delay", type=float, default=0.2, help="seconds between requests")
    args = ap.parse_args()

    stats: dict[int, int] = {}
    with httpx.Client(timeout=15) as client:
        for i in range(args.count):
            # ~5% unknown users (-> 400), ~3% huge amounts (-> 402), rest normal
            roll = random.random()
            user = random.randint(1, 100) if roll > 0.05 else random.randint(1000, 2000)
            amount = round(random.uniform(5, 500), 2) if roll < 0.95 else 25000
            try:
                code = client.post(f"{args.url}/orders", json={"user_id": user, "item": f"item-{i}", "amount": amount}).status_code
            except httpx.HTTPError as exc:
                print("request failed:", exc)
                code = 0
            stats[code] = stats.get(code, 0) + 1
            time.sleep(args.delay)
    print("done. status code counts:", dict(sorted(stats.items())))


if __name__ == "__main__":
    main()
