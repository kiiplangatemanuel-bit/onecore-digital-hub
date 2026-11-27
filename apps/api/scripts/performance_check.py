#!/usr/bin/env python3
"""Bounded, read-only API latency baseline for an explicitly supplied OneCore API.

This is a diagnostic load probe, not a capacity certification or business-flow
benchmark. It calls only GET health/readiness and the anonymous identity boundary.
No credentials are accepted or sent. A JSON report records measured latency,
throughput, status counts and failures for reproducible CI comparisons.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


ENDPOINTS = (
    ("/health", frozenset({200})),
    ("/ready", frozenset({200})),
    ("/api/v1/auth/me", frozenset({401, 403})),
)


class ProbeError(ValueError):
    """Invalid probe configuration or unsafe target."""


@dataclass
class Sample:
    path: str
    status: int | None
    elapsed_ms: float
    ok: bool
    error: str | None = None


def validate_base_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ProbeError("Base URL must be an absolute HTTP(S) URL.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ProbeError("Base URL must not contain credentials, query parameters, or fragments.")
    if parsed.path not in {"", "/"}:
        raise ProbeError("Base URL must identify the API origin, without a path prefix.")
    if parsed.scheme == "http" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ProbeError("Plain HTTP is allowed only for a loopback test service.")
    return value.strip().rstrip("/")


def request_once(base_url: str, path: str, expected: frozenset[int], timeout: float) -> Sample:
    request = Request(
        f"{base_url}{path}",
        headers={"Accept": "application/json", "User-Agent": "OneCore-ReadOnly-PerfProbe/1.0"},
        method="GET",
    )
    started = time.perf_counter()
    status: int | None = None
    try:
        try:
            response = urlopen(request, timeout=timeout)
        except HTTPError as error:
            response = error
        with response:
            status = int(response.status)
            response.read(16 * 1024)
        elapsed = (time.perf_counter() - started) * 1000
        return Sample(path, status, elapsed, status in expected,
                      None if status in expected else "unexpected_http_status")
    except (URLError, TimeoutError, OSError) as error:
        elapsed = (time.perf_counter() - started) * 1000
        return Sample(path, status, elapsed, False, type(error).__name__)


def percentile(values: list[float], fraction: float) -> float:
    """Nearest-rank percentile, stable for small CI samples."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return round(ordered[index], 3)


def summarize(samples: list[Sample], elapsed_seconds: float) -> dict[str, Any]:
    by_path: dict[str, Any] = {}
    for path, _ in ENDPOINTS:
        group = [sample for sample in samples if sample.path == path]
        timings = [sample.elapsed_ms for sample in group]
        statuses = Counter(str(sample.status) if sample.status is not None else "network_error" for sample in group)
        by_path[path] = {
            "requests": len(group),
            "successes": sum(sample.ok for sample in group),
            "failures": sum(not sample.ok for sample in group),
            "status_counts": dict(sorted(statuses.items())),
            "latency_ms": {
                "min": round(min(timings), 3) if timings else 0.0,
                "mean": round(statistics.fmean(timings), 3) if timings else 0.0,
                "p50": percentile(timings, 0.50),
                "p95": percentile(timings, 0.95),
                "p99": percentile(timings, 0.99),
                "max": round(max(timings), 3) if timings else 0.0,
            },
        }
    total = len(samples)
    failures = sum(not sample.ok for sample in samples)
    return {
        "probe": "onecore-read-only-api-baseline-v1",
        "scope": "GET /health, GET /ready, anonymous GET /api/v1/auth/me",
        "requests": total,
        "successes": total - failures,
        "failures": failures,
        "duration_seconds": round(elapsed_seconds, 3),
        "throughput_requests_per_second": round(total / elapsed_seconds, 3) if elapsed_seconds > 0 else 0.0,
        "endpoints": by_path,
    }


def run_probe(base_url: str, requests: int =  90, concurrency: int = 10, timeout: float = 5.0) -> dict[str, Any]:
    """Run bounded concurrent GET requests and return reproducible measurements."""
    base = validate_base_url(base_url)
    if requests < 3 or requests > 3000:
        raise ProbeError("Request count must be between 3 and 3000.")
    if concurrency < 1 or concurrency > 50 or concurrency > requests:
        raise ProbeError("Concurrency must be between 1 and 50 and no greater than request count.")
    if timeout <= 0 or timeout > 30:
        raise ProbeError("Timeout must be greater than 0 and no more than 30 seconds.")
    jobs = [ENDPOINTS[index % len(ENDPOINTS)] for index in range(requests)]
    started = time.perf_counter()
    samples: list[Sample] = []
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(request_once, base, path, expected, timeout) for path, expected in jobs]
        for future in as_completed(futures):
            samples.append(future.result())
    elapsed = time.perf_counter() - started
    return summarize(samples, elapsed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True, help="API origin; no credentials or path prefix.")
    parser.add_argument("--requests", type=int, default= 90, help="Total GET requests (3–3000; default 90).")
    parser.add_argument("--concurrency", type=int, default=10, help="Concurrent workers (1–50; default 10).")
    parser.add_argument("--timeout", type=float, default=5.0, help="Per-request timeout in seconds.")
    parser.add_argument("--report", type=Path, help="Optional path for a machine-readable JSON report.")
    args = parser.parse_args(argv)
    try:
        report = run_probe(args.base_url, args.requests, args.concurrency, args.timeout)
    except ProbeError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 2
    rendered = json.dumps(report, indent=2, sort_keys=True)
    print(rendered)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
