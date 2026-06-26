from __future__ import annotations

import json
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from threading import Thread
from unittest.mock import patch, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from start import http_json, wait_for_health, parse_args


class _HealthHandler(BaseHTTPRequestHandler):
    """Tiny handler that returns {"status":"ok"} on GET /api/health."""

    def do_GET(self):
        body = json.dumps({"status": "ok"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        data = self.rfile.read(length) if length else b""
        body = json.dumps({"received": True, "data": json.loads(data) if data else None}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass  # suppress server logs during tests


@pytest.fixture(scope="module")
def test_server():
    server = HTTPServer(("127.0.0.1", 0), _HealthHandler)
    port = server.server_address[1]
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield port
    server.shutdown()


class TestHttpJson:
    def test_get_json(self, test_server):
        result = http_json(f"http://127.0.0.1:{test_server}/api/health")
        assert result == {"status": "ok"}

    def test_post_json(self, test_server):
        result = http_json(
            f"http://127.0.0.1:{test_server}/api/auth/login",
            method="POST",
            data={"username": "admin", "password": "admin"},
        )
        assert result["received"] is True
        assert result["data"]["username"] == "admin"

    def test_post_with_headers(self, test_server):
        result = http_json(
            f"http://127.0.0.1:{test_server}/api/seed",
            method="POST",
            headers={"Authorization": "Bearer testtoken"},
        )
        assert result["received"] is True

    def test_connection_refused(self):
        with pytest.raises(Exception):
            http_json("http://127.0.0.1:1/nope", timeout=0.5)


class TestWaitForHealth:
    def test_healthy_server(self, test_server):
        assert wait_for_health(f"http://127.0.0.1:{test_server}/api/health", timeout_sec=5) is True

    def test_unreachable_server(self):
        assert wait_for_health("http://127.0.0.1:1/api/health", timeout_sec=2) is False


class TestParseArgs:
    def test_defaults(self):
        with patch("sys.argv", ["start.py"]):
            args = parse_args()
            assert args.no_build is False
            assert args.seed is False
            assert args.down is False
            assert args.reset is False

    def test_seed_flag(self):
        with patch("sys.argv", ["start.py", "--seed"]):
            args = parse_args()
            assert args.seed is True

    def test_down_flag(self):
        with patch("sys.argv", ["start.py", "--down"]):
            args = parse_args()
            assert args.down is True

    def test_reset_flag(self):
        with patch("sys.argv", ["start.py", "--reset"]):
            args = parse_args()
            assert args.reset is True

    def test_no_build_flag(self):
        with patch("sys.argv", ["start.py", "--no-build"]):
            args = parse_args()
            assert args.no_build is True

    def test_combined_flags(self):
        with patch("sys.argv", ["start.py", "--seed", "--no-build"]):
            args = parse_args()
            assert args.seed is True
            assert args.no_build is True
