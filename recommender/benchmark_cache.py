"""Paired real-HTTP cache-miss/hit benchmark. No cache deletion or account writes."""
import csv
import json
import math
import statistics
import time
import uuid
import httpx

from benchmark_report import HERE, publish

CASE_IDS = (31, 36, 41, 46, 51, 56, 59, 63, 69, 81)


def percentile95(values):
    return sorted(values)[math.ceil(.95 * len(values)) - 1]


def main():
    run_id = uuid.uuid4().hex[:10]
    rows = []
    with (HERE / "discover_cases.csv").open(encoding="utf-8-sig", newline="") as f:
        intents = {int(row["id"]): row["query"] for row in csv.DictReader(f)}
    with httpx.Client(timeout=25, trust_env=False) as client:
        health = client.get("http://127.0.0.1:8091/health")
        health.raise_for_status()
        info = health.json()
        if not info["model_configured"]:
            raise RuntimeError("The AI cache benchmark requires a configured provider.")
        # Direct genre requests use the local content path.
        warmup = client.post("http://127.0.0.1:8080/song/discover", json={"intent": "Jazz"})
        warmup.raise_for_status()
        if warmup.json()["data"]["mode"] != "content":
            raise RuntimeError("Content service unavailable or missing Jazz catalog")

        def fetch(intent):
            started = time.perf_counter()
            response = client.post("http://127.0.0.1:8080/song/discover", json={"intent": intent})
            ms = (time.perf_counter() - started) * 1000
            response.raise_for_status()
            result = response.json()
            if result["code"] != 0:
                raise RuntimeError("Discover request failed")
            return result["data"], ms

        for i in CASE_IDS:
            # A recorded unique reference ensures a miss without flushing other users' Redis keys.
            intent = intents[i] + f" Request reference: {run_id}-{i}."
            cold, elapsed = fetch(intent)
            if cold["cached"] or len(cold["songs"]) != 10 or len({s["songId"] for s in cold["songs"]}) != 10:
                raise RuntimeError(f"Invalid cold response for #{i}")
            row = {"case": i, "intent": intent, "miss_ms": round(elapsed, 3), "mode": cold["mode"], "hits_ms": []}
            if cold["mode"] == "agent":
                signature = [(s["songId"], s["recommendationReason"]) for s in cold["songs"]]
                for _ in range(3):
                    hit, elapsed = fetch(intent)
                    if not hit["cached"] or hit["mode"] != "agent":
                        raise RuntimeError(f"Expected a Redis hit for #{i}")
                    if signature != [(s["songId"], s["recommendationReason"]) for s in hit["songs"]]:
                        raise RuntimeError(f"Changed song order or reason for #{i}")
                    row["hits_ms"].append(round(elapsed, 3))
                row["same_output"] = True
            # Fallbacks stay in the report, never silently counted as successful cache hits.
            rows.append(row)
            print(f"#{i}: {cold['mode']}, miss {row['miss_ms']:.1f} ms, hits {row['hits_ms']}", flush=True)
    paired = [r for r in rows if r["hits_ms"]]
    if not paired:
        raise RuntimeError("No valid AI cache pairs. Previous report unchanged.")
    misses = [r["miss_ms"] for r in paired]
    paired_hits = [statistics.median(r["hits_ms"]) for r in paired]
    hit_median = statistics.median(paired_hits)
    miss_median = statistics.median(misses)
    report = {
        "status": "complete", "run_id": run_id, "service": info,
        "protocol": "10 fresh AI-intent requests, each followed by 3 identical requests if agent mode succeeded; persistent local HTTP connection; default-content warmup; no cache deletion; no parallel load. Paired aggregate uses median of three hits per query. Includes HTTP, Java, MySQL, Redis and uncached Python/model time. Unique references are part of the recorded query.",
        "scope": "Local repeated-request cache benefit, not global site latency, production traffic, model speedup or measured database-load reduction.",
        "attempted_queries": len(rows), "paired_queries": len(paired),
        "fallback_queries": sum(r["mode"] == "fallback" for r in rows),
        "content_queries": sum(r["mode"] == "content" for r in rows),
        "hit_requests": sum(len(r["hits_ms"]) for r in rows),
        "miss_median_ms": miss_median, "paired_hit_median_ms": hit_median,
        "median_latency_reduction_percent": 100*(1-hit_median/miss_median),
        "miss_p95_ms": percentile95(misses), "paired_hit_p95_ms": percentile95(paired_hits),
        "all_paired_outputs_identical": all(r["same_output"] for r in paired), "rows": rows,
    }
    publish("cache-benchmark.json", report, ["benchmark_cache.py", "discover_cases.csv", "agent.py",
            "intent.py", "retrieval.py", "../server/src/main/java/com/discovify/service/DiscoveryService.java"])
    print(json.dumps({k:v for k,v in report.items() if k!="rows"}, indent=2))


if __name__ == "__main__":
    main()
