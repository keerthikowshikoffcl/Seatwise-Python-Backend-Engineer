# Seatwise design and API

The first design choice is where to decide ownership. The browser can show a stale map, so the database decides whether a seat is available at write time.

```mermaid
sequenceDiagram
    participant A as Guest A
    participant B as Guest B
    participant S as BookingService
    participant D as SQLite
    A->>S: Hold C5 and C6
    S->>D: Acquire write lock and check both claims
    B->>S: Hold C6
    D-->>S: Commit both claims
    S-->>A: Return hold ID and expiry
    S->>D: Check C6 after lock release
    D-->>S: Existing claim
    S-->>B: HTTP 409
    A->>S: Confirm before expiry
    S->>D: Validate owner and state, then commit
    S-->>A: Return booking receipt
```

## Data and invariants

| Table | Key | What it protects |
|---|---|---|
| reservations | id, unique (owner, request_key) | A retry of the same request points at the same reservation. |
| claims | seat, foreign key to reservations.id | At most one active claim for a seat. |

`reservations.seats` records a sorted, comma-delimited snapshot of up to four validated IDs. This keeps the receipt readable after release. The normalized claims table is the authority for occupancy. An expiry index bounds the cleanup search.

```mermaid
stateDiagram-v2
    [*] --> Held
    Held --> Booked: Confirm before expiry
    Held --> Released: Release by owner
    Held --> Expired: Server clock reaches expiry
    Expired --> [*]
    Released --> [*]
    Booked --> [*]
```

## Code walkthrough

- `BookingService.hold` validates the set, takes a SQLite write lock with `BEGIN IMMEDIATE`, removes expired claims and checks the request key. It commits every new claim together. If any conflict is raised the transaction rolls back.
- A repeat key with the same seats returns the current state, including expired or released. A repeat key with different seats returns 409. A new hold needs a new key. One visitor can have one active hold.
- `finish` checks ownership and current state under the same write lock. Repeating the same completed action is safe. A different visitor gets a 404. A late or contradictory transition gets a 409.
- `snapshot` omits expired holds immediately. Physical cleanup waits until a subsequent successful hold transaction. The client subscribes to a full status map and fetches its own receipts separately.
- A clock function is injected for the exact-boundary expiry test. The test never sleeps for two minutes.

## Cost and scale

For S seats and C current claims the snapshot builds a dictionary in O(S + C) time and space. With k requested seats, sorting costs O(k log k) and indexed occupancy checks cost roughly O(k log S), plus lock waiting and expiry cleanup. k is limited to four. Each open stream checks for changes once a second. One writer and polling are the first scale limits. A bus for change events and row-level locks in a transactional database are a future design for multiple venues.

## API contract

All paths below start at `/api`. For visitor-specific requests send the same UUIDv4 in `X-Visitor`. Confirm and release use an empty JSON object. Generate new keys with `uuid.uuid4()`.

| Method and route | Input | Output |
|---|---|---|
| GET /seats | None | Price in rupees and state for each seat |
| GET /stream | EventSource | Changed snapshots in SSE format |
| GET /mine | Visitor header | Server seconds and active or booked records |
| POST /holds | Visitor header, seats and request_id | ID, status, total_inr and expires_at in epoch seconds |
| POST /holds/{id}/confirm | Visitor header and {} | Booked receipt |
| POST /holds/{id}/release | Visitor header and {} | Released receipt |

```python
from uuid import uuid4
import httpx

with httpx.Client(
    base_url="http://127.0.0.1:8101/api/", headers={"X-Visitor": str(uuid4())}
) as c:
    r = c.post("holds", json={"seats": ["C5", "C6"], "request_id": str(uuid4())})
    r.raise_for_status()
    hold = r.json()
    print(hold)
    print(c.post(f"holds/{hold['id']}/confirm", json={}).json())
```

The example requires C5 and C6 to be available. A new, unused data directory makes it repeatable.
