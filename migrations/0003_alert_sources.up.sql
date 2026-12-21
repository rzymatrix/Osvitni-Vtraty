-- 0003 alert sources: combine several alert sources into one consistent alert list per school.
-- Times are UTC ISO-8601 text; `day` columns are Europe/Kyiv calendar dates (YYYY-MM-DD).

-- The volunteer archive sometimes had no end time and guessed start + 30 min.
ALTER TABLE alerts ADD COLUMN end_estimated INTEGER NOT NULL DEFAULT 0;

-- When each source has data. Time outside these spans means "unknown", not "no alerts".
-- Archives: recomputed from the alerts themselves after every import (oblast = '' = all oblasts).
-- alerts.in.ua: one span per successful download of one oblast's last month, merged.
CREATE TABLE source_coverage (
    id           INTEGER PRIMARY KEY,
    source       TEXT NOT NULL,
    oblast       TEXT NOT NULL DEFAULT '',
    covered_from TEXT NOT NULL,
    covered_to   TEXT NOT NULL,
    CHECK (covered_from < covered_to)
);
CREATE INDEX idx_source_coverage_source ON source_coverage (source, oblast, covered_from);

-- The school being analysed. Only Kyiv for now; oblast / raion choice comes later.
-- alert_scope: 'oblast' = the area counts as under alert while any part of the oblast is
-- (the same in every source, so all days are comparable); 'raion' = only whole-oblast alerts and
-- alerts of the school's raion (and hromada, if set); days with oblast-only data fall back.
CREATE TABLE schools (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    oblast      TEXT NOT NULL,
    raion       TEXT NOT NULL DEFAULT '',
    hromada     TEXT NOT NULL DEFAULT '',
    alert_scope TEXT NOT NULL DEFAULT 'oblast' CHECK (alert_scope IN ('oblast', 'raion'))
);
INSERT INTO schools (id, name, oblast) VALUES (1, 'Школа', 'м. Київ');

-- The school's alert list: alerts that overlap are merged into one. Rebuilt by
-- `flask build-school-alerts` (and after every import); never edited by hand.
CREATE TABLE school_alerts (
    id            INTEGER PRIMARY KEY,
    school_id     INTEGER NOT NULL REFERENCES schools (id) ON DELETE CASCADE,
    started_at    TEXT NOT NULL,
    finished_at   TEXT NOT NULL,
    alert_level   TEXT NOT NULL DEFAULT '',          -- 'red' if any part was red, else 'yellow' / ''
    sources       TEXT NOT NULL,                     -- e.g. 'archive_official' or 'a+b' across days
    end_estimated INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX idx_school_alerts_school_started ON school_alerts (school_id, started_at);

-- Which source each day of the school's list came from. source NULL = no source covers the day.
CREATE TABLE school_alert_days (
    school_id   INTEGER NOT NULL REFERENCES schools (id) ON DELETE CASCADE,
    day         TEXT NOT NULL,
    source      TEXT,
    granularity TEXT CHECK (granularity IN ('oblast', 'raion')),
    PRIMARY KEY (school_id, day)
);
