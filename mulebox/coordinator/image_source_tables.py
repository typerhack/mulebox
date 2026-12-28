"""The tables of where jobs pull Docker images from (image_sources.py), apart so migrate.py
imports no handler."""

TABLES = ("""CREATE TABLE IF NOT EXISTS image_sources (
    project TEXT PRIMARY KEY,
    sources TEXT NOT NULL,
    by TEXT,
    origin TEXT,
    at REAL NOT NULL
)""", """CREATE TABLE IF NOT EXISTS image_source_changes (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL,
    sources TEXT,
    by TEXT,
    origin TEXT,
    at REAL NOT NULL
)""")

# Each try to download an image from a source (image_tries.py, M33.20), kept like the job rows.
TRIES = ("""CREATE TABLE IF NOT EXISTS image_tries (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    image TEXT NOT NULL,
    source TEXT NOT NULL,
    outcome TEXT NOT NULL,
    seconds REAL,
    bytes INTEGER,
    at REAL NOT NULL
)""", "CREATE INDEX IF NOT EXISTS image_tries_at ON image_tries (at)")
