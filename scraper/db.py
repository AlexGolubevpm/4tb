import pathlib
import sqlite3

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);

-- Сырые ответы WP REST API: пост целиком как JSON.
CREATE TABLE IF NOT EXISTS wp_posts (
    id INTEGER PRIMARY KEY,           -- WP post id
    modified TEXT,
    json TEXT NOT NULL,
    fetched_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS wp_taxonomies (
    rest_base TEXT PRIMARY KEY,       -- ключ, под которым term ids лежат в посте
    slug TEXT,
    name TEXT,
    json TEXT
);

CREATE TABLE IF NOT EXISTS wp_terms (
    taxonomy TEXT NOT NULL,           -- rest_base таксономии
    term_id INTEGER NOT NULL,
    name TEXT,
    link TEXT,
    json TEXT,
    PRIMARY KEY (taxonomy, term_id)
);

-- Fallback-путь через HTML: очередь и кэш страниц.
CREATE TABLE IF NOT EXISTS crawl_queue (
    url TEXT PRIMARY KEY,
    status TEXT DEFAULT 'pending',    -- pending | done | error
    last_error TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS raw_pages (
    url TEXT PRIMARY KEY,
    html BLOB,                        -- gzip
    http_status INTEGER,
    fetched_at TEXT DEFAULT (datetime('now'))
);

-- Нормализованная база знаний.
CREATE TABLE IF NOT EXISTS movies (
    id INTEGER PRIMARY KEY,
    source_post_id INTEGER UNIQUE,
    dvd_code TEXT,
    title TEXT,
    release_date TEXT,
    description TEXT,
    poster_url TEXT,
    source_url TEXT,
    parsed_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_movies_code ON movies (dvd_code);

CREATE TABLE IF NOT EXISTS entities (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,               -- actress | studio | label | director | tag | category
    name TEXT NOT NULL,
    source_url TEXT,
    UNIQUE (kind, name)
);

CREATE TABLE IF NOT EXISTS movie_entities (
    movie_id INTEGER NOT NULL REFERENCES movies (id),
    entity_id INTEGER NOT NULL REFERENCES entities (id),
    PRIMARY KEY (movie_id, entity_id)
);

CREATE TABLE IF NOT EXISTS parse_errors (
    source TEXT,
    reason TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Задачи, запущенные из веб-интерфейса (история переживает перезапуски).
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    command TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',  -- running|done|error|killed|aborted
    pid INTEGER,
    log_path TEXT,
    exit_code INTEGER,
    started_at TEXT DEFAULT (datetime('now')),
    finished_at TEXT
);
"""


def connect() -> sqlite3.Connection:
    path = pathlib.Path(config.DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.executescript(SCHEMA)
    return conn


def get_meta(conn, key, default=None):
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(conn, key, value):
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()
