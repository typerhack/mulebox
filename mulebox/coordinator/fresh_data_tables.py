"""The store's part of data projects keep fresh (fresh_data.py), apart as migrate.py reads it."""

STEPS = ("ALTER TABLE workers ADD COLUMN fresh_data TEXT",
         "ALTER TABLE workers ADD COLUMN data_asked TEXT",
         "CREATE TABLE IF NOT EXISTS data_off (project TEXT NOT NULL, name TEXT NOT NULL, "
         "at REAL NOT NULL, PRIMARY KEY (project, name))")
