import os
import sqlite3
from pathlib import Path

DB_PATH = Path(os.getenv("TVRAISER_DB_PATH", "data/tvraiser.db"))


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sensor_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                temp_c REAL NOT NULL,
                level_pct INTEGER NOT NULL,
                recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            );

            CREATE INDEX IF NOT EXISTS idx_readings_device_time
                ON sensor_readings(device_id, recorded_at DESC);

            CREATE TABLE IF NOT EXISTS cards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                header TEXT NOT NULL,
                function_name TEXT NOT NULL,
                device_id TEXT NOT NULL DEFAULT 'coffee-esp32-1',
                content TEXT NOT NULL DEFAULT '',
                size TEXT NOT NULL DEFAULT 'medium',
                icon TEXT NOT NULL DEFAULT '☕',
                accent_color TEXT NOT NULL DEFAULT '#ff6b2b',
                updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            );
            """
        )
        # Seed default TV dashboard cards if empty
        count = conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
        if count == 0:
            conn.executemany(
                """
                INSERT INTO cards (header, function_name, device_id, content, size, icon, accent_color)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    ("Coffee Machine", "CoffeeStatus", "coffee-esp32-1", "Brewing telemetry", "large", "☕", "#ff6b2b"),
                    ("Local Clock", "TimeStatus", "system", "System time & date", "medium", "🕒", "#00d4ff"),
                    ("System Alerts", "UpdateNotifications", "coffee-esp32-1", "Latest sensor events", "medium", "⚡", "#f5b041"),
                    ("Temperature Trend", "CreateChart", "coffee-esp32-1", "Last 20 readings (°C)", "wide", "📈", "#2ecc71"),
                ],
            )
