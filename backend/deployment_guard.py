"""Optional hosted-demo controls. Local V11 behavior is unchanged."""
import hmac
import os
import time
from collections import deque
from threading import Lock
from flask import g, jsonify, request


def install_demo_guard(app):
    if os.getenv("DEPLOYMENT_MODE", "0") != "1":
        return
    code = os.getenv("DEMO_ACCESS_CODE", "")
    limit = max(1, int(os.getenv("DEMO_REQUEST_LIMIT", "8")))
    if not code and os.getenv("ALLOW_PUBLIC_DEMO", "0") != "1":
        raise RuntimeError("Configure DEMO_ACCESS_CODE or explicitly enable ALLOW_PUBLIC_DEMO=1.")
    lock = Lock()
    recent = deque()
    active = False

    @app.before_request
    def guard():
        nonlocal active
        if request.method == "OPTIONS" or request.path == "/api/health":
            return
        if request.path not in ("/api/chat", "/api/generate-best-plan"):
            return jsonify(error="Endpoint not available in hosted demo."), 404
        if code and not hmac.compare_digest(
            request.headers.get("X-ResearchIQ-Demo-Code", "").encode("utf-8"),
            code.encode("utf-8"),
        ):
            return jsonify(code="DEMO_CODE_REQUIRED", error="A valid demo access code is required."), 401
        if request.method != "POST":
            return jsonify(error="Method not allowed."), 405
        with lock:
            now = time.monotonic()
            while recent and now - recent[0] >= 86400:
                recent.popleft()
            if active:
                return jsonify(error="ResearchIQ is busy with another research request. Please try again shortly."), 429
            if len(recent) >= limit:
                return jsonify(error="The demo research allowance is exhausted. Please try again later."), 429
            recent.append(now)
            active = True
            g.demo_slot = True

    @app.teardown_request
    def release(_exception):
        nonlocal active
        if getattr(g, "demo_slot", False):
            with lock:
                active = False
            g.demo_slot = False
