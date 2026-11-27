from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from scripts.performance_check import ProbeError, run_probe, validate_base_url


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status = 401 if self.path == "/api/v1/auth/me" else 200
        body = b'{"status":"ok","service":"onecore-api"}'
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


@pytest.fixture
def api_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()


def test_probe_measures_read_only_endpoints_and_emits_percentiles(api_server):
    report = run_probe(api_server, requests=30, concurrency=5, timeout=2)
    assert report["requests"] == 30
    assert report["successes"] == 30
    assert report["failures"] == 0
    assert report["duration_seconds"] > 0
    assert report["throughput_requests_per_second"] > 0
    assert report["endpoints"]["/health"]["requests"] == 10
    assert report["endpoints"]["/ready"]["requests"] == 10
    auth = report["endpoints"]["/api/v1/auth/me"]
    assert auth["status_counts"] == {"401": 10}
    assert auth["latency_ms"]["p50"] >= 0
    assert auth["latency_ms"]["p95"] >= auth["latency_ms"]["p50"]
    assert auth["latency_ms"]["p99"] >= auth["latency_ms"]["p95"]


@pytest.mark.parametrize("url", [
    "https://user:secret@example.test",
    "https://example.test/api",
    "https://example.test?token=secret",
    "http://example.test",
    "ftp://example.test",
])
def test_probe_rejects_unsafe_target_urls(url):
    with pytest.raises(ProbeError):
        validate_base_url(url)


@pytest.mark.parametrize(("requests", "concurrency", "timeout"), [
    (2, 1, 1), (3001, 1, 1), (10, 51, 1), (10, 11, 1), (10, 1, 31),
])
def test_probe_rejects_unbounded_work(requests, concurrency, timeout):
    with pytest.raises(ProbeError):
        run_probe("http://127.0.0.1:8000", requests, concurrency, timeout)
