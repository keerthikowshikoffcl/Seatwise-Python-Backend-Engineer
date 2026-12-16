import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app.booking import BookingService
from app.main import app
from app.web import application
from fastapi import HTTPException
from fastapi.testclient import TestClient

from tests import storage


class BoundaryTests(unittest.TestCase):
    def test_health_and_frontend(self):
        with TestClient(app) as c:
            self.assertEqual(c.get("/healthz").json(), {"status": "ok"})
            self.assertEqual(c.get("/").status_code, 200)
            self.assertEqual(c.get("/static/app.js").status_code, 200)
            self.assertEqual(c.post("/api/unknown", content="test").status_code, 415)
            self.assertEqual(
                c.post(
                    "/api/unknown", json={}, headers={"Sec-Fetch-Site": "cross-site"}
                ).status_code,
                403,
            )

    def test_fail_closed(self):
        with (
            patch.dict(os.environ, APP_ENV="production", APP_PASSWORD="short"),
            self.assertRaises(RuntimeError),
        ):
            application("Test", "1")

    def test_production_auth(self):
        pw = "random-for-this-test-only"
        with (
            patch.dict(os.environ, APP_ENV="production", APP_PASSWORD=pw),
            TestClient(application("Test", "1")) as c,
        ):
            self.assertEqual(c.get("/healthz").status_code, 200)
            self.assertEqual(c.get("/docs").status_code, 401)
            self.assertEqual(c.get("/docs", auth=("demo", pw)).status_code, 404)


class BookingTests(unittest.TestCase):
    def setUp(self):
        self.t = 1000
        self.service = BookingService(Path(storage.name) / str(uuid4()), lambda: self.t)
        self.user = uuid4()

    def test_concurrent_single_winner(self):
        def compete(_):
            try:
                return self.service.hold(uuid4(), uuid4(), ["A1"])["status"]
            except HTTPException as error:
                return error.status_code

        with ThreadPoolExecutor(12) as pool:
            outcomes = list(pool.map(compete, range(20)))
        self.assertEqual(outcomes.count("held"), 1)
        self.assertEqual(outcomes.count(409), 19)

    def test_group_all_or_nothing(self):
        self.service.hold(self.user, uuid4(), ["A1"])
        with self.assertRaises(HTTPException):
            self.service.hold(uuid4(), uuid4(), ["A2", "A1"])
        self.assertEqual(self.service.snapshot()["A2"]["status"], "free")

    def test_exact_expiry(self):
        first = self.service.hold(self.user, uuid4(), ["A1"])
        self.t += 120
        self.assertEqual(self.service.snapshot()["A1"]["status"], "free")
        with self.assertRaises(HTTPException):
            self.service.finish(self.user, first["id"], "confirm")
        self.service.hold(uuid4(), uuid4(), ["A1"])

    def test_retry_and_ownership(self):
        key = uuid4()
        row = self.service.hold(self.user, key, ["C1", "A1"])
        self.assertEqual(row, self.service.hold(self.user, key, ["A1", "C1"]))
        with self.assertRaises(HTTPException):
            self.service.hold(self.user, key, ["A3"])
        with self.assertRaises(HTTPException):
            self.service.finish(uuid4(), row["id"], "release")
        for _ in range(2):
            self.assertEqual(
                self.service.finish(self.user, row["id"], "confirm")["status"], "booked"
            )
        self.t += 999
        self.assertEqual(self.service.snapshot()["A1"]["status"], "booked")
        with self.assertRaises(HTTPException):
            self.service.finish(self.user, row["id"], "release")

    def test_release_api(self):
        with TestClient(app) as c:
            headers = {"X-Visitor": str(self.user)}
            data = {"seats": ["F1"], "request_id": str(uuid4())}
            self.assertEqual(c.post("/api/holds", json=data).status_code, 422)
            r = c.post("/api/holds", json=data, headers=headers).json()
            self.assertEqual(r["total_inr"], 450)
            url = "/api/holds/" + r["id"] + "/release"
            self.assertEqual(
                c.post(url, json={}, headers=headers).json()["status"], "released"
            )
            self.assertEqual(
                c.get("/api/mine", headers=headers).json()["reservations"], []
            )
            for invalid in [["F1", "F1"], ["G9"], []]:
                self.assertEqual(
                    c.post(
                        "/api/holds", json={**data, "seats": invalid}, headers=headers
                    ).status_code,
                    422,
                )
