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
