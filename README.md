# Raise Idle TV Screens from the Dead

# TVRaiser V1

TVRaiser turns idle TV screens into ambient dashboards for the smart devices in your home or office. Check your coffee machine's brewing status, the weather, the time, notifications and charts at a glance, on a screen that would otherwise sit dark.

An ESP32 (or any device that can send an HTTP request) posts sensor data to a PHP backend. You design modular "cards" in a web admin UI, and a dashboard page renders them full-screen on the TV.

> Project write-up: [TV Raiser on Hackster.io](https://www.hackster.io/mikroller/tv-raiser-raise-idle-screens-from-the-dead-c48793)

[![License: GNU](https://img.shields.io/badge/license-GNU-blue.svg)](#license) [![Languages: JavaScript | Node.js](https://img.shields.io/badge/languages-JavaScript%20%7C%20Node.js-green.svg)](#tech-stack) [![GitHub repo size](https://img.shields.io/github/repo-size/migit/TVRaiser)](#)


<!-- TODO: replace with a photo or short GIF of a real TV showing live cards. -->
<img width="1797" height="1329" alt="TVRaiser_ Repurposing Idle TV Screens for Smart Home Information - visual selection (1)" src="https://github.com/user-attachments/assets/e38bbdca-d64b-48e4-afdf-78f1f26b1ba2" />

---

# TVRaiser v2

**Repurpose idle or retired TVs into real-time ambient smart-home and office dashboards.**

TVRaiser v2 is a ground-up modernization of the original TVRaiser project. It replaces legacy PHP, CodeIgniter, MySQL, and heavy Node.js setups with a single, lightweight **FastAPI + SQLite (WAL) + Server-Sent Events (SSE)** service. New ESP32 sensor readings and dashboard card updates push directly to every open TV browser in real time with zero polling and zero page reloads.

---

## Key Features

* **Real-Time TV Dashboard (`/`):** Zero-build, high-contrast dark UI designed for 10-foot viewing on smart TVs (including Tizen browsers) with a live clock, alert ticker, telemetry bar, and 20-point temperature trend chart.
* **Instant Live Updates (SSE):** Uses Server-Sent Events (`/api/events`) so sensor updates appear on screen the moment your ESP32 posts them.
* **Embedded SQLite (WAL Mode):** Zero external database servers required. Tables and starter cards initialize automatically on first boot.
* **Hardened Ingestion API (`POST /api/sensor`):** Protected by constant-time `X-Device-Token` verification (`hmac.compare_digest`), strict Pydantic bounds validation, and parameterized queries.
* **Protected Admin UI (`/admin`):** Manage dashboard cards and settings behind HTTP Basic Auth.
* **Resilient ESP32 Firmware:** Updated `postdata.ino` sketch using an untracked `secrets.h`, explicit HTTP timeouts, and exponential backoff with jitter.
* **One-Command Docker Deploy:** Clean `Dockerfile` and `compose.yaml` with persistent volume storage for SQLite.

---

## Project Structure

```text
.
├── app/
│   ├── __init__.py
│   ├── db.py              # SQLite (WAL) connection, schema init & starter cards
│   └── main.py            # FastAPI routes, auth, SSE broadcaster & validation
├── static/
│   ├── index.html         # Real-time TV kiosk dashboard
│   ├── admin.html         # Card management admin panel
│   └── styles.css         # Shared dark/burnt-orange industrial theme
├── firmware/
│   └── postdata/
│       ├── postdata.ino           # Hardened ESP32 HTTP POST sketch
│       └── secrets.h.example      # Wi-Fi & device token template
├── .env.example           # Environment variable template
├── .gitignore             # Excludes .env, secrets.h, SQLite data & caches
├── compose.yaml           # Docker Compose stack
├── Dockerfile             # Production container image
└── requirements.txt       # Python dependencies
```

---

## Quick Start

### 1. Configure Environment Variables
Copy the template and set your own strong secrets:

```bash
cp .env.example .env
```

Edit `.env` to set:
* `TVRAISER_DEVICE_TOKEN` — long random string used by your ESP32 devices.
* `TVRAISER_ADMIN_USER` — username for `/admin` (default: `admin`).
* `TVRAISER_ADMIN_PASS` — strong password for `/admin`.

### 2. Run the Server

**Option A: Docker Compose (Recommended)**
```bash
docker compose up -d --build
```

**Option B: Local Python**
```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Once running:
* **TV Dashboard:** `http://<server-ip>:8000/`
* **Admin Panel:** `http://<server-ip>:8000/admin`

---

## Verify Sensor Ingestion

Test the endpoint with `curl` before flashing your ESP32:

```bash
# 1. Missing token (should return 401 Unauthorized)
curl -i -X POST http://localhost:8000/api/sensor \
  -H "Content-Type: application/json" \
  -d '{"device_id":"coffee-esp32-1","temp":74.5,"level":88}'

# 2. Valid token (should return 201 Created and update the TV live)
curl -i -X POST http://localhost:8000/api/sensor \
  -H "Content-Type: application/json" \
  -H "X-Device-Token: <your-token>" \
  -d '{"device_id":"coffee-esp32-1","temp":74.5,"level":88}'
```

---

## ESP32 Firmware Setup

1. Copy `firmware/postdata/secrets.h.example` to `firmware/postdata/secrets.h` (this file is git-ignored).
2. Update `WIFI_SSID`, `WIFI_PASSWORD`, `POST_URL` (pointing to `http://<server-ip>:8000/api/sensor`), and `DEVICE_TOKEN` (matching `TVRAISER_DEVICE_TOKEN` in `.env`).
3. Open `firmware/postdata/postdata.ino` in the Arduino IDE or PlatformIO and flash it to your ESP32.
4. Watch the serial monitor at `115200` baud to verify `201` responses.

---

## Security Notes

* **Never commit `.env` or `secrets.h`** — both are excluded by `.gitignore`.
* **LAN vs. WAN:** Plain HTTP is fine on an isolated home-lab or IoT VLAN. If you expose TVRaiser outside your local network, place it behind a TLS-terminating reverse proxy (e.g., Caddy, Traefik, or Nginx Proxy Manager) and switch the ESP32 sketch to `WiFiClientSecure`.
* **Rotate tokens:** If a device token is compromised, update `TVRAISER_DEVICE_TOKEN` in `.env`, restart the container, and re-flash affected ESP32 devices.

---

## License

This project is open source under the **GNU General Public License v3.0 (GPL-3.0)**, matching the original TVRaiser license.
