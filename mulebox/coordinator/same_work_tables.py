"""The tables of same_work.py, apart so migrate.py imports no handler (M34.9)."""

TABLES = ("""CREATE TABLE IF NOT EXISTS same_work_paths (
    job_id TEXT PRIMARY KEY,
    paths TEXT NOT NULL
)""", """CREATE TABLE IF NOT EXISTS same_work_pairs (
    at REAL NOT NULL,
    project TEXT NOT NULL,
    job TEXT NOT NULL,
    leader TEXT NOT NULL,
    other TEXT PRIMARY KEY,
    likely INTEGER NOT NULL,
    shared INTEGER
)""")
