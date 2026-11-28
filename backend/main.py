
import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import db
import services as s
from loop import alert_loop


# ---------- Startup and shutdown ----------

@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    db.seed()

    alert_task = asyncio.create_task(alert_loop())

    yield

    alert_task.cancel()
    try:
        await alert_task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="QueueSense API",
    description="Smart queue management and waiting-time prediction system",
    version="1.0.0",
    lifespan=lifespan
)


# ---------- CORS ----------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ---------- Error handling ----------

@app.exception_handler(s.QueueError)
async def queue_error_handler(request, exc):
    raise HTTPException(
        status_code=exc.status,
        detail=exc.message
    )


# ---------- Request models ----------

class JoinRequest(BaseModel):
    venue_id: str
    name: str
    phone: str
    priority: bool = False
    travel_min: int = 15


class CancelRequest(BaseModel):
    phone: str


class VenueRequest(BaseModel):
    name: str
    kind: str = "clinic"
    counters: int = 1
    avg_service: float = 8.0


class StatusRequest(BaseModel):
    status: str


class NoticeRequest(BaseModel):
    notice: str


class DelayRequest(BaseModel):
    minutes: float


# ---------- Basic endpoint ----------

@app.get("/")
def home():
    return {
        "message": "Welcome to QueueSense API",
        "docs": "/docs"
    }


# ---------- Venue endpoints ----------

@app.get("/venues")
def list_venues():
    return s.list_venues()


@app.post("/venues")
def register_venue(data: VenueRequest):
    return s.register_venue(
        data.name,
        data.kind,
        data.counters,
        data.avg_service
    )


@app.post("/venues/{venue_id}/status")
def set_venue_status(venue_id: str, data: StatusRequest):
    s.set_venue_status(venue_id, data.status)
    return {"ok": True}


@app.post("/venues/{venue_id}/notice")
def set_venue_notice(venue_id: str, data: NoticeRequest):
    s.set_notice(venue_id, data.notice)
    return {"ok": True}


@app.post("/venues/{venue_id}/delay")
def set_venue_delay(venue_id: str, data: DelayRequest):
    s.set_delay(venue_id, data.minutes)
    return {"ok": True}


# ---------- Queue endpoints ----------

@app.post("/join")
def join_queue(data: JoinRequest):
    return s.join(
        data.venue_id,
        data.name,
        data.phone,
        data.priority,
        data.travel_min
    )


@app.get("/status/{token_id}")
def get_status(token_id: int):
    return s.status(token_id)


@app.get("/my-token")
def get_my_token(phone: str):
    return s.my_token(phone)


@app.post("/cancel/{token_id}")
def cancel_token(token_id: int, data: CancelRequest):
    return s.cancel(token_id, data.phone)


@app.post("/confirm/{token_id}")
def confirm_token(token_id: int):
    return s.confirm(token_id)


@app.post("/call-next/{venue_id}")
def call_next(venue_id: str):
    result = s.call_next(venue_id)
    return {
        "called": result,
        "message": "Next person called" if result else "No one is waiting"
    }


@app.get("/queue/{venue_id}")
def get_queue(venue_id: str):
    return s.queue_view(venue_id)


@app.get("/waiting/{venue_id}")
def get_waiting(venue_id: str):
    return s.waiting(venue_id)


# ---------- Messages and alerts ----------

@app.get("/messages/{token_id}")
def get_messages(token_id: int, after: int = 0):
    return s.get_messages(token_id, after)


# ---------- Waiting-time prediction ----------

@app.get("/predict/{venue_id}")
def predict_wait(venue_id: str, ahead: int = None):
    return s.eta_detail(venue_id, ahead)


# ---------- Demo simulation ----------

@app.post("/simulate/{venue_id}")
def simulate_queue(venue_id: str, n: int = 3):
    n = max(0, min(n, 50))
    return s.simulate(venue_id, n)


# ---------- Admin reset ----------

@app.post("/admin/reset")
def reset_system():
    return s.reset()


# ---------- Frontend files ----------

WEB_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "web"
)

if os.path.isdir(WEB_DIR):
    app.mount(
        "/",
        StaticFiles(directory=WEB_DIR, html=True),
        name="web"
    )
