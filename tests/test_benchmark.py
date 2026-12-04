import math
import csv

import benchmark


def test_benchmark_delay_uses_created_and_published_times():
    delay = benchmark.delay_seconds(
        "2026-11-27T12:00:00.000000+00:00",
        "2026-11-27T12:00:02.500000Z",
    )
    assert delay == 2.5


def test_benchmark_statistics():
    stats = benchmark.summarize([1.0, 2.0, 3.0])
    assert stats["mean"] == 2.0
    assert math.isclose(stats["std_dev"], math.sqrt(2 / 3))
    assert stats["min"] == 1.0
    assert stats["max"] == 3.0


def test_benchmark_posts_events_and_exports_csv(tmp_path, monkeypatch):
    events = []

    class Response:
        def __init__(self, body):
            self.body = body
            self.status_code = 200
        def raise_for_status(self):
            pass
        def json(self):
            return self.body

    class FakeSession:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def post(self, url, *, json, timeout):
            events.append(json)
            return Response({"status": "ACCEPTED"})
        def get(self, url, *, timeout):
            rows = []
            for index, event in enumerate(events, start=1):
                rows.append({
                    "corda_tx_id": event["corda_tx_id"],
                    "status": "PUBLISHED",
                    "created_at": "2026-11-27T12:00:00Z",
                    "published_at": "2026-11-27T12:00:00.500Z",
                    "proof_id": f"PROOF-{index}",
                    "hedera_topic": "0.0.1",
                    "hedera_seq": index,
                })
            return Response(rows)

    csv_path = tmp_path / "benchmark.csv"
    monkeypatch.setattr(benchmark.requests, "Session", FakeSession)
    monkeypatch.setattr(benchmark, "CSV_PATH", str(csv_path))

    results = benchmark.run_benchmark(count=3)

    assert len(events) == len(results) == 3
    assert all(result["delay_seconds"] == 0.5 for result in results)
    with csv_path.open(newline="", encoding="utf-8") as source:
        exported = list(csv.DictReader(source))
    assert len(exported) == 3
    assert exported[0]["status"] == "PUBLISHED"
