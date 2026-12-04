import csv
import statistics
import sys
import time

import requests

API = "http://localhost:8001"
GATEWAY = "http://localhost:10050"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 30


def make_doc(i):
    return {
        "document": {
            "name": "Bench Patient",
            "national_id": f"BENCH{i:06d}",
            "phone": "+216 00 000 000",
            "address": "Rue Fictive",
            "date_of_birth": "1990-01-01",
            "report": {"test": "Glycemie", "value": "0.95", "unit": "g/L"},
            "report_date": "2026-11-28",
        },
        "document_type": "lab_report",
    }


def events_after(seq):
    r = requests.get(f"{GATEWAY}/events", params={"after": seq}, timeout=10)
    r.raise_for_status()
    return r.json()


def run_once(i):
    before = max((e["seq"] for e in events_after(0)), default=0)
    t0 = time.perf_counter()
    r = requests.post(f"{API}/cases", json=make_doc(i), timeout=120)
    t1 = time.perf_counter()
    r.raise_for_status()
    tx = r.json()["corda_tx_id"]
    while True:
        if any(e["corda_tx_id"] == tx for e in events_after(before)):
            t2 = time.perf_counter()
            break
        if time.perf_counter() - t1 > 30:
            raise RuntimeError("Event not detected within 30 s")
        time.sleep(0.02)
    return (t1 - t0) * 1000, (t2 - t1) * 1000


def summary(name, values):
    v = sorted(values)
    p95 = v[int(0.95 * (len(v) - 1))]
    print(f"{name:<26} mean={statistics.mean(v):8.1f}  median={statistics.median(v):8.1f}  "
          f"p95={p95:8.1f}  min={v[0]:8.1f}  max={v[-1]:8.1f}  (ms)")


def main():
    print("Warm-up run (not counted)...")
    run_once(0)
    rows = []
    for i in range(1, N + 1):
        create_ms, detect_ms = run_once(i)
        rows.append((i, round(create_ms, 1), round(detect_ms, 1)))
        print(f"run {i:3d}/{N}: create={create_ms:8.1f} ms   detection={detect_ms:6.1f} ms")
    with open("benchmark_results.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["run", "create_ms", "detection_ms"])
        w.writerows(rows)
    print()
    summary("Create (POST /cases)", [r[1] for r in rows])
    summary("Detection (event visible)", [r[2] for r in rows])
    print("\nResults saved in benchmark_results.csv")


main()
