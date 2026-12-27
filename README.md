# TVRaiser v2 (FastAPI + Real-Time SSE + SQLite)

A complete ground-up modernization of `migit/TVRaiser` that **ditches PHP, CodeIgniter, MySQL setup, and Node.js builds** in favor of a single, fast Python service with live Server-Sent Events (SSE) push updates.

## What Changed
- **Backend:** FastAPI (`app/main.py`) with Pydantic validation, constant-time `X-Device-Token` auth, and HTTP Basic Auth on `/admin`.
- **Database:** Embedded SQLite (`WAL` mode) — zero separate database server to manage.
- **Real-time TV Dashboard:** Live push updates via Server-Sent Events (`/api/events`) so new ESP32 readings appear instantly without polling or page reloads.
- **Zero-Build UI:** Clean industrial burnt-orange & dark dashboard (`static/index.html`) + card management UI (`static/admin.html`) served directly by FastAPI.
- **Firmware:** ESP32 JSON POST sketch (`firmware/postdata/postdata.ino`) with `secrets.h` and exponential backoff.

## Quick Start (Local Python)

```bash
cp .env.example .env
# Edit .env and set TVRAISER_DEVICE_TOKEN and TVRAISER_ADMIN_PASS

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Quick Start (Docker Compose)

```bash
cp .env.example .env
docker compose up -d --build
```

- **TV Dashboard:** `http://localhost:8000/`
- **Admin UI:** `http://localhost:8000/admin` (uses `TVRAISER_ADMIN_USER` / `TVRAISER_ADMIN_PASS`)
- **ESP32 Endpoint:** `POST http://<server-ip>:8000/api/sensor`

## Test With `curl`

```bash
curl -i -X POST http://localhost:8000/api/sensor \
  -H "Content-Type: application/json" \
  -H "X-Device-Token: <your-token>" \
  -d '{"device_id":"coffee-esp32-1","temp":74.5,"level":88}'
```
