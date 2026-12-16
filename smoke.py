"""Probe a temporary production process on loopback with disposable data and credentials."""

import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent


def check(value, reason):
    if not value:
        raise RuntimeError(reason)


def exercise(client):
    from concurrent.futures import ThreadPoolExecutor
    from uuid import uuid4

    def race(_):
        headers = {"X-Visitor": str(uuid4())}
        payload = {"seats": ["C5", "C6"], "request_id": str(uuid4())}
        response = client.post("/api/holds", headers=headers, json=payload)
        return response, headers

    with ThreadPoolExecutor(max_workers=20) as pool:
        attempts = list(pool.map(race, range(20)))
    statuses = [r.status_code for r, _ in attempts]
    successes = statuses.count(200)
    conflicts = statuses.count(409)
    check((successes, conflicts) == (1, 19), "Expected one winning hold")
    print(
        f"PASS  20 competing HTTP requests, {successes} hold and {conflicts} conflicts"
    )
    first, headers = next((r, h) for r, h in attempts if r.status_code == 200)
    data = first.json()
    check(data["total_inr"] == 1300, "Bad price")
    receipt = client.post(
        f"/api/holds/{data['id']}/confirm", headers=headers, json={}
    ).json()
    check(receipt["status"] == "booked", "Booking not confirmed")
    with client.stream("GET", "/api/stream") as response:
        line = next(response.iter_lines())
        check(
            json.loads(line.removeprefix("data: "))["C5"]["status"] == "booked",
            "Stale stream",
        )
    print("PASS  C5 + C6 confirmed, INR 1300, stream reports booked")


def run():
    with tempfile.TemporaryDirectory() as scratch:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        pw = secrets.token_urlsafe(32)
        env = dict(
            os.environ,
            APP_ENV="local",
            BIND_HOST="127.0.0.1",
            PORT=str(port),
            APP_PASSWORD=pw,
            DATA_DIR=scratch,
        )
        for name in ["SCORER_URL", "CHAT_ENDPOINT"]:
            env.pop(name, None)
        worker = subprocess.Popen(
            [sys.executable, "serve.py", "--production"], cwd=ROOT, env=env
        )
        try:
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=10
            ) as client:
                for _ in range(240):
                    if worker.poll() is not None:
                        raise RuntimeError("Server exited early")
                    try:
                        if client.get("/healthz").status_code == 200:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(0.25)
                else:
                    raise RuntimeError("Server did not start within 60 seconds")
                check(
                    client.get("/").status_code == 401,
                    "Unauthenticated request was accepted",
                )
                client.auth = ("demo", pw)
                check(
                    client.get("/").status_code == 200, "Authenticated request failed"
                )
                check(client.get("/docs").status_code == 404, "Docs should be disabled")
                print("PASS  health, authentication and production route settings")
                exercise(client)
        finally:
            worker.terminate()
            try:
                worker.wait(timeout=20)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait()


if __name__ == "__main__":
    run()
