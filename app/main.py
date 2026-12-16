import os
import time
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Header
from fastapi.responses import StreamingResponse
from pydantic import UUID4, BaseModel, ConfigDict, Field

from .booking import BookingService
from .web import application, database_path, snapshots

service = BookingService(
    database_path("seatwise"), seed=os.getenv("SEED_SHOW", "1") == "1"
)
app = application("Seatwise", "1.0.0", service.db)
Guest = Annotated[UUID4, Header(alias="X-Visitor")]


class Hold(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seats: list[str] = Field(min_length=1, max_length=4)
    request_id: UUID4


class Seat(BaseModel):
    price_inr: int
    status: Literal["free", "booked", "held"]


class Reservation(BaseModel):
    id: UUID
    seats: list[str]
    status: Literal["held", "booked", "released", "expired"]
    total_inr: int
    expires_at: int | None


class Portfolio(BaseModel):
    server_time: int
    reservations: list[Reservation]


@app.get("/api/seats", response_model=dict[str, Seat])
def seats():
    return service.snapshot()


@app.get(
    "/api/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
async def stream():
    return snapshots(service.snapshot)


@app.get("/api/mine", response_model=Portfolio)
def mine(guest: Guest):
    return {"reservations": service.mine(guest), "server_time": int(time.time())}


@app.post("/api/holds", response_model=Reservation)
def hold(body: Hold, guest: Guest):
    return service.hold(guest, body.request_id, body.seats)


@app.post("/api/holds/{ref}/{action}", response_model=Reservation)
def finish(ref: UUID, action: Literal["confirm", "release"], guest: Guest, body: dict):
    return service.finish(guest, ref, action)
