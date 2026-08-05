"""Post navbati. SQLite — alohida server kerak emas."""

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    platform      TEXT NOT NULL,
    kind          TEXT NOT NULL,
    topic         TEXT,
    caption       TEXT NOT NULL,
    hashtags      TEXT,
    media_paths   TEXT NOT NULL DEFAULT '[]',
    image_spec    TEXT,
    scheduled_at  TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'draft',
    external_id   TEXT,
    error         TEXT,
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status, scheduled_at);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

# status oqimi:
#   draft     -> AI yozdi, hali rasm/video tayyor emas
#   pending   -> tayyor, sizga tasdiqqa yuborildi
#   approved  -> siz tasdiqladingiz, vaqti kelishi kutilyapti
#   published -> joylandi
#   rejected  -> siz rad etdingiz
#   failed    -> joylashda xato


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def init() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def add_post(
    platform: str,
    kind: str,
    caption: str,
    scheduled_at: str,
    topic: str | None = None,
    hashtags: str | None = None,
    media_paths: list[str] | None = None,
    image_spec: dict | None = None,
) -> int:
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO posts
               (platform, kind, topic, caption, hashtags, media_paths,
                image_spec, scheduled_at, status, created_at)
               VALUES (?,?,?,?,?,?,?,?,'draft',?)""",
            (
                platform,
                kind,
                topic,
                caption,
                hashtags,
                json.dumps(media_paths or []),
                json.dumps(image_spec) if image_spec else None,
                scheduled_at,
                now_iso(),
            ),
        )
        return cur.lastrowid


def get_post(post_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    return _row_to_dict(row) if row else None


def list_by_status(status: str, limit: int = 100) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM posts WHERE status = ? ORDER BY scheduled_at LIMIT ?",
            (status, limit),
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def due_posts(status: str = "approved") -> list[dict]:
    """Vaqti kelgan postlar."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM posts WHERE status = ? AND scheduled_at <= ? ORDER BY scheduled_at",
            (status, now_iso()),
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def update(post_id: int, **fields) -> None:
    if not fields:
        return
    if "media_paths" in fields and isinstance(fields["media_paths"], list):
        fields["media_paths"] = json.dumps(fields["media_paths"])
    sets = ", ".join(f"{k} = ?" for k in fields)
    with connect() as conn:
        conn.execute(f"UPDATE posts SET {sets} WHERE id = ?", (*fields.values(), post_id))


def count_scheduled(platform: str, day: str) -> int:
    """Bir kunda shu platformaga nechta post rejalashtirilgan (limitni nazorat qilish uchun)."""
    with connect() as conn:
        row = conn.execute(
            """SELECT COUNT(*) AS c FROM posts
               WHERE platform = ? AND substr(scheduled_at, 1, 10) = ?
                 AND status NOT IN ('rejected', 'failed')""",
            (platform, day),
        ).fetchone()
    return row["c"]


# --------------------------------------------------------------------------
# Sozlamalar — panel orqali kiritilgan kalitlar shu jadvalda turadi.
# .env fayli zaxira sifatida qoladi: bazada topilmasa .env dan o'qiladi.
# --------------------------------------------------------------------------

_settings_ready = False


def _ensure_settings(conn: sqlite3.Connection) -> None:
    global _settings_ready
    if not _settings_ready:
        conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        _settings_ready = True


def get_setting(key: str) -> str | None:
    with connect() as conn:
        _ensure_settings(conn)
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_setting(key: str, value: str | None) -> None:
    """Bo'sh qiymat kalitni o'chiradi — .env dagi qiymatga qaytiladi."""
    with connect() as conn:
        _ensure_settings(conn)
        if value is None or value == "":
            conn.execute("DELETE FROM settings WHERE key = ?", (key,))
        else:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )


def all_settings() -> dict[str, str]:
    with connect() as conn:
        _ensure_settings(conn)
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    return {r["key"]: r["value"] for r in rows}


def _row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["media_paths"] = json.loads(d.get("media_paths") or "[]")
    if d.get("image_spec"):
        d["image_spec"] = json.loads(d["image_spec"])
    return d
