"""The tables some schema upgrades of migrate.py add, as SQL, kept apart so that module holds the
steps and their logic (migrate.py's notes say what each is for)."""

JOB_STEPS = """
CREATE TABLE IF NOT EXISTS job_steps (
    job_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    stage TEXT NOT NULL,
    started_at REAL NOT NULL,
    finished_at REAL,
    exit_code INTEGER,
    bytes_downloaded INTEGER,
    failing_line TEXT,
    PRIMARY KEY (job_id, seq)
)
"""
PROJECT_ORDERS = """
CREATE TABLE IF NOT EXISTS project_orders (
    order_id TEXT PRIMARY KEY,
    grp TEXT NOT NULL,
    worker TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at REAL NOT NULL,
    taken_at REAL,
    done_at REAL,
    exit_code INTEGER,
    output TEXT
)
"""
STORAGE_KEEPS = """
CREATE TABLE IF NOT EXISTS storage_keeps (
    project TEXT NOT NULL,
    branch TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    PRIMARY KEY (project, branch)
)
"""
PROJECT_BRANCHES = """
CREATE TABLE IF NOT EXISTS project_branches (
    project TEXT NOT NULL,
    client TEXT NOT NULL,
    branches TEXT NOT NULL,
    seen_at REAL NOT NULL,
    PRIMARY KEY (project, client)
)
"""
STORAGE_SWEEPS = """
CREATE TABLE IF NOT EXISTS storage_sweeps (
    worker TEXT NOT NULL,
    started REAL NOT NULL,
    body TEXT NOT NULL,
    PRIMARY KEY (worker, started)
)
"""
SETTING_ASKS = """
CREATE TABLE IF NOT EXISTS setting_asks (
    ask_id TEXT PRIMARY KEY,
    node TEXT NOT NULL,
    setting TEXT NOT NULL,
    value TEXT NOT NULL,
    reason TEXT NOT NULL,
    project TEXT,
    job_id TEXT,
    client TEXT,
    asked_at REAL NOT NULL,
    state TEXT NOT NULL,
    answer TEXT,
    change_id TEXT,
    told_at REAL
)"""
SETTING_CHANGES = """
CREATE TABLE IF NOT EXISTS setting_changes (
    change_id TEXT PRIMARY KEY,
    node TEXT,
    setting TEXT NOT NULL,
    old TEXT,
    new TEXT,
    how TEXT NOT NULL,
    asked TEXT,
    by TEXT,
    at REAL NOT NULL,
    in_force_at REAL,
    undo_of TEXT
)"""
