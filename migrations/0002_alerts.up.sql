-- 0002 alerts: alert history from the archive (and later alerts.in.ua). Times are UTC ISO-8601.
CREATE TABLE alerts (
    id          INTEGER PRIMARY KEY,
    source      TEXT NOT NULL,              -- 'archive_official', later 'alerts_in_ua'
    source_id   TEXT NOT NULL,              -- natural key within the source
    oblast      TEXT NOT NULL,
    raion       TEXT NOT NULL DEFAULT '',
    hromada     TEXT NOT NULL DEFAULT '',
    level       TEXT NOT NULL CHECK (level IN ('oblast', 'raion', 'hromada')),
    started_at  TEXT NOT NULL,
    finished_at TEXT,                       -- NULL while the alert is still active
    alert_level TEXT NOT NULL DEFAULT '',   -- 'red' | 'yellow' | '' (unknown)
    UNIQUE (source, source_id)
);
CREATE INDEX idx_alerts_oblast_started ON alerts (oblast, started_at);
