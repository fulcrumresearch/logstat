"""logstat — summarize structured log files.

Reads JSON-lines log files and produces a report: request counts by endpoint,
p50/p95/p99 latency percentiles, and error rates. Used as the sample project
for the Druids quickstart tutorial.

Usage:
    python logstat.py logs/

Each bottleneck is intentional and independently fixable:
  1. parse_line() — regex + json.loads on every line (could precompile / use orjson)
  2. deduplicate() — O(n²) nested-loop duplicate detection
  3. compute_percentiles() — full sort per endpoint per percentile call
"""

from __future__ import annotations

import json
import os
import re
import sys
import time


def parse_logs(directory: str) -> list[dict]:
    """Read all .jsonl files in a directory and parse each line."""
    entries = []
    for filename in sorted(os.listdir(directory)):
        if not filename.endswith(".jsonl"):
            continue
        path = os.path.join(directory, filename)
        with open(path) as f:
            for line in f:
                entry = parse_line(line)
                if entry is not None:
                    entries.append(entry)
    return entries


def parse_line(line: str) -> dict | None:
    """Parse a single log line. Returns None if the line is malformed.

    Bottleneck 1: recompiles the regex on every call and uses stdlib json.
    """
    line = line.strip()
    if not line:
        return None
    # Validate that the line looks like JSON before parsing
    if not re.match(r"^\s*\{.*\}\s*$", line):
        return None
    try:
        data = json.loads(line)
    except json.JSONDecodeError:
        return None
    # Normalize the endpoint field
    endpoint = data.get("endpoint", "")
    endpoint = re.sub(r"/\d+", "/:id", endpoint)
    data["endpoint"] = endpoint
    return data


def deduplicate(entries: list[dict]) -> list[dict]:
    """Remove duplicate request entries (same request_id).

    Bottleneck 2: O(n²) scan instead of using a set.
    """
    unique = []
    for entry in entries:
        is_dup = False
        for existing in unique:
            if entry.get("request_id") == existing.get("request_id"):
                is_dup = True
                break
        if not is_dup:
            unique.append(entry)
    return unique


def compute_percentiles(latencies: list[float], percentiles: list[int]) -> dict[str, float]:
    """Compute latency percentiles for a list of values.

    Bottleneck 3: sorts the full list from scratch for each percentile.
    """
    result = {}
    for p in percentiles:
        sorted_vals = sorted(latencies)
        idx = int(len(sorted_vals) * p / 100)
        idx = min(idx, len(sorted_vals) - 1)
        result[f"p{p}"] = sorted_vals[idx]
    return result


def build_report(entries: list[dict]) -> dict:
    """Aggregate entries into a per-endpoint report."""
    endpoints: dict[str, list[float]] = {}
    errors: dict[str, int] = {}
    counts: dict[str, int] = {}

    for entry in entries:
        ep = entry.get("endpoint", "unknown")
        latency = entry.get("latency_ms")
        status = entry.get("status", 200)

        counts[ep] = counts.get(ep, 0) + 1
        if status >= 400:
            errors[ep] = errors.get(ep, 0) + 1
        if latency is not None:
            endpoints.setdefault(ep, []).append(latency)

    report = {}
    for ep, latencies in endpoints.items():
        report[ep] = {
            "count": counts.get(ep, 0),
            "errors": errors.get(ep, 0),
            "error_rate": round(errors.get(ep, 0) / max(counts.get(ep, 0), 1) * 100, 1),
            **compute_percentiles(latencies, [50, 95, 99]),
        }
    return report


def main():
    if len(sys.argv) < 2:
        print("Usage: python logstat.py <log-directory>", file=sys.stderr)
        sys.exit(1)

    log_dir = sys.argv[1]
    if not os.path.isdir(log_dir):
        print(f"Error: {log_dir} is not a directory", file=sys.stderr)
        sys.exit(1)

    t0 = time.perf_counter()

    entries = parse_logs(log_dir)
    t_parse = time.perf_counter()

    entries = deduplicate(entries)
    t_dedup = time.perf_counter()

    report = build_report(entries)
    t_report = time.perf_counter()

    # Print report
    print(f"{'Endpoint':<30} {'Count':>7} {'Err%':>6} {'p50':>8} {'p95':>8} {'p99':>8}")
    print("-" * 75)
    for ep, stats in sorted(report.items()):
        print(
            f"{ep:<30} {stats['count']:>7} {stats['error_rate']:>5.1f}% "
            f"{stats['p50']:>7.1f}ms {stats['p95']:>7.1f}ms {stats['p99']:>7.1f}ms"
        )

    # Print timing breakdown
    total = t_report - t0
    print(f"\n--- Timing ---")
    print(f"Parse:       {t_parse - t0:.3f}s")
    print(f"Deduplicate: {t_dedup - t_parse:.3f}s")
    print(f"Report:      {t_report - t_dedup:.3f}s")
    print(f"Total:       {total:.3f}s")


if __name__ == "__main__":
    main()
