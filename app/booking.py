"""One performance, one SQLite writer. All time comparisons use server seconds."""

from hashlib import sha256
from time import time
from uuid import uuid4

from fastapi import HTTPException

from .web import Database

SCHEMA = """
CREATE TABLE IF NOT EXISTS reservations (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, request_key TEXT NOT NULL,
    seats TEXT NOT NULL, expires INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('held','booked','released','expired')),
    UNIQUE(owner,request_key)
);
CREATE INDEX IF NOT EXISTS expiry ON reservations(status,expires);
CREATE TABLE IF NOT EXISTS claims (
    seat TEXT PRIMARY KEY, reservation TEXT NOT NULL REFERENCES reservations(id)
);
CREATE INDEX IF NOT EXISTS claim_owner ON claims(reservation);
"""
SEATS = {
    f"{row}{n}": (900 if row in "AB" else 650 if row in "CD" else 450)
    for row in "ABCDEF"
    for n in range(1, 13)
}
HOLD_SECONDS = 120


def fingerprint(token):
    return sha256(str(token).encode()).hexdigest()


def view(row, now):
    seats = row["seats"].split(",")
    state = row["status"]
    if state == "held" and row["expires"] <= now:
        state = "expired"
    return {
        "id": row["id"],
        "seats": seats,
        "status": state,
        "total_inr": sum(SEATS[x] for x in seats),
        "expires_at": row["expires"] if state == "held" else None,
    }


class BookingService:
    def __init__(self, path, clock=time, seed=False):
        self.db = Database(path, SCHEMA)
        self.clock = clock
        if seed:
            with self.db.connect(True) as c:
                if not c.execute("SELECT 1 FROM reservations LIMIT 1").fetchone():
                    for seat in [
                        "A1",
                        "A2",
                        "A6",
                        "A7",
                        "A8",
                        "A12",
                        "B3",
                        "B4",
                        "B5",
                        "B9",
                        "C1",
                        "C2",
                        "C8",
                        "C9",
                        "C10",
                        "D5",
                        "D6",
                        "D11",
                        "D12",
                        "E2",
                        "E3",
                        "E7",
                        "F9",
                    ]:
                        c.execute(
                            "INSERT INTO reservations VALUES(?,?,?,?,?,?)",
                            (seat, "sample", seat, seat, 0, "booked"),
                        )
                        c.execute("INSERT INTO claims VALUES(?,?)", (seat, seat))

    def snapshot(self):
        with self.db.connect() as c:
            now = int(self.clock())
            rows = c.execute(
                """SELECT seat,status FROM claims JOIN reservations ON reservation=id
                              WHERE status='booked' OR (status='held' AND expires>?)""",
                (now,),
            )
            states = {r["seat"]: r["status"] for r in rows}
        return {
            s: {"price_inr": p, "status": states.get(s, "free")}
            for s, p in SEATS.items()
        }

    def mine(self, token):
        with self.db.connect() as c:
            now = int(self.clock())
            return [
                view(r, now)
                for r in c.execute(
                    """SELECT * FROM reservations WHERE owner=?
                      AND (status='booked' OR (status='held' AND expires>?)) ORDER BY rowid DESC""",
                    (fingerprint(token), now),
                )
            ]

    def hold(self, token, request_key, seats):
        if (
            len(set(seats)) != len(seats)
            or not 1 <= len(seats) <= 4
            or not set(seats) <= SEATS.keys()
        ):
            raise HTTPException(422, "Choose one to four different seats on the map.")
        order = ",".join(sorted(seats))
        owner = fingerprint(token)
        with self.db.connect(True) as c:
            now = int(self.clock())
            # Reclaim just the newly expired holds using the status/expiry index.
            c.execute(
                """DELETE FROM claims WHERE reservation IN
                         (SELECT id FROM reservations WHERE status='held' AND expires<=?)""",
                (now,),
            )
            c.execute(
                "UPDATE reservations SET status='expired' WHERE status='held' AND expires<=?",
                (now,),
            )
            existing = c.execute(
                "SELECT * FROM reservations WHERE owner=? AND request_key=?",
                (owner, str(request_key)),
            ).fetchone()
            if existing:
                if existing["seats"] != order:
                    raise HTTPException(
                        409, "That request key was already used with other seats."
                    )
                return view(existing, now)
            if c.execute(
                "SELECT 1 FROM reservations WHERE owner=? AND status='held'", (owner,)
            ).fetchone():
                raise HTTPException(409, "Finish or release your current hold first.")
            if any(
                c.execute("SELECT 1 FROM claims WHERE seat=?", (s,)).fetchone()
                for s in seats
            ):
                raise HTTPException(
                    409, "Another guest has claimed a seat. Select again."
                )
            ref = str(uuid4())
            c.execute(
                "INSERT INTO reservations VALUES(?,?,?,?,?,?)",
                (ref, owner, str(request_key), order, now + HOLD_SECONDS, "held"),
            )
            c.executemany("INSERT INTO claims VALUES(?,?)", [(s, ref) for s in seats])
            return view(
                c.execute("SELECT * FROM reservations WHERE id=?", (ref,)).fetchone(),
                now,
            )

    def finish(self, token, ref, action):
        target = {"confirm": "booked", "release": "released"}[action]
        with self.db.connect(True) as c:
            now = int(self.clock())
            row = c.execute(
                "SELECT * FROM reservations WHERE id=? AND owner=?",
                (str(ref), fingerprint(token)),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Hold not found.")
            current = view(row, now)
            if current["status"] == target:
                return current
            if current["status"] != "held":
                raise HTTPException(
                    409, "This reservation is already closed or expired."
                )
            c.execute("UPDATE reservations SET status=? WHERE id=?", (target, str(ref)))
            if target == "released":
                c.execute("DELETE FROM claims WHERE reservation=?", (str(ref),))
            return view(
                c.execute(
                    "SELECT * FROM reservations WHERE id=?", (str(ref),)
                ).fetchone(),
                now,
            )
