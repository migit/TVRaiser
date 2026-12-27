import asyncio
import hashlib
import hmac
import json
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.db import get_conn, init_db

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

DEVICE_TOKEN = os.getenv("TVRAISER_DEVICE_TOKEN", "")
ADMIN_USER = os.getenv("TVRAISER_ADMIN_USER", "admin")
ADMIN_PASS = os.getenv("TVRAISER_ADMIN_PASS", "")

security = HTTPBasic()

# In-memory SSE subscriber queues for instant TV updates
subscribers: set[asyncio.Queue] = set()


async def broadcast_event(event_type: str, payload: dict) -> None:
    msg = f"event: {event_type}\ndata: {json.dumps(payload)}\n\n"
    dead = []
    for queue in subscribers:
        try:
            queue.put_nowait(msg)
        except asyncio.QueueFull:
            dead.append(queue)
    for queue in dead:
        subscribers.discard(queue)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="TVRaiser v2", version="2.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def require_device_token(x_device_token: str = Header(default="")) -> str:
    if not DEVICE_TOKEN or not x_device_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unauthorized")
    if not hmac.compare_digest(DEVICE_TOKEN, x_device_token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unauthorized")
    return hashlib.sha256(x_device_token.encode()).hexdigest()


def require_admin(credentials: HTTPBasicCredentials = Depends(security)) -> str:
    if not ADMIN_PASS:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Set TVRAISER_ADMIN_PASS in .env to enable admin routes",
        )
    user_ok = secrets.compare_digest(credentials.username, ADMIN_USER)
    pass_ok = secrets.compare_digest(credentials.password, ADMIN_PASS)
    if not (user_ok and pass_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


class SensorPayload(BaseModel):
    device_id: str = Field(default="coffee-esp32-1", pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    temp: float = Field(..., ge=-20.0, le=150.0)
    level: int = Field(..., ge=0, le=100)


class CardCreate(BaseModel):
    header: str = Field(..., min_length=1, max_length=60)
    function_name: Literal[
        "CoffeeStatus",
        "WeatherStatus",
        "TimeStatus",
        "UpdateNotifications",
        "CreateChart",
    ] = "CoffeeStatus"
    device_id: str = Field(default="coffee-esp32-1", pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    content: str = Field(default="", max_length=240)
    size: Literal["medium", "large", "wide"] = "medium"
    icon: str = Field(default="📡", max_length=8)
    accent_color: str = Field(default="#ff6b2b", pattern=r"^#[0-9a-fA-F]{6}$")


@app.get("/", response_class=HTMLResponse)
async def tv_dashboard():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/admin", response_class=HTMLResponse)
async def admin_ui(_admin: str = Depends(require_admin)):
    return FileResponse(STATIC_DIR / "admin.html")


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "2.0.0"}


@app.post("/api/sensor", status_code=status.HTTP_201_CREATED)
async def ingest_sensor(
    payload: SensorPayload,
    _token_hash: str = Depends(require_device_token),
):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO sensor_readings (device_id, temp_c, level_pct) VALUES (?, ?, ?)",
            (payload.device_id, round(payload.temp, 2), payload.level),
        )
        row = conn.execute(
            "SELECT id, device_id, temp_c, level_pct, recorded_at FROM sensor_readings WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()

    record = dict(row)
    await broadcast_event("sensor", record)
    return {"status": "recorded", "reading": record}


@app.get("/api/dashboard-state")
async def dashboard_state():
    with get_conn() as conn:
        cards = [dict(r) for r in conn.execute("SELECT * FROM cards ORDER BY id ASC").fetchall()]
        latest_rows = conn.execute(
            """
            SELECT r.*
            FROM sensor_readings r
            INNER JOIN (
                SELECT device_id, MAX(id) AS max_id
                FROM sensor_readings
                GROUP BY device_id
            ) latest ON r.id = latest.max_id
            """
        ).fetchall()
        latest = {r["device_id"]: dict(r) for r in latest_rows}
        history_rows = conn.execute(
            "SELECT device_id, temp_c, level_pct, recorded_at FROM sensor_readings ORDER BY id DESC LIMIT 20"
        ).fetchall()
        history = [dict(r) for r in reversed(history_rows)]

    return {"cards": cards, "latest": latest, "history": history}


@app.get("/api/events")
async def sse_events(request: Request):
    queue: asyncio.Queue = asyncio.Queue(maxsize=32)
    subscribers.add(queue)

    async def stream():
        try:
            yield "event: ping\ndata: {}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield msg
                except asyncio.TimeoutError:
                    yield "event: ping\ndata: {}\n\n"
        finally:
            subscribers.discard(queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/cards", status_code=status.HTTP_201_CREATED)
async def create_card(card: CardCreate, _admin: str = Depends(require_admin)):
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO cards (header, function_name, device_id, content, size, icon, accent_color)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                card.header,
                card.function_name,
                card.device_id,
                card.content,
                card.size,
                card.icon,
                card.accent_color,
            ),
        )
        row = conn.execute("SELECT * FROM cards WHERE id = ?", (cur.lastrowid,)).fetchone()
    created = dict(row)
    await broadcast_event("cards", {"action": "created", "card": created})
    return created


@app.delete("/api/cards/{card_id}")
async def delete_card(card_id: int, _admin: str = Depends(require_admin)):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM cards WHERE id = ?", (card_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="card_not_found")
    await broadcast_event("cards", {"action": "deleted", "id": card_id})
    return {"status": "deleted", "id": card_id}
