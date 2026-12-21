-- 0004 whole-school timetable + calculation settings.
-- Teachers and rooms are deliberately not stored: the calculation does not need them.

-- Moment (UTC) up to which school_alerts is complete; later lessons are "no data yet".
ALTER TABLE schools ADD COLUMN alerts_until TEXT;

-- One current timetable per school; importing a file replaces it.
CREATE TABLE timetables (
    school_id   INTEGER PRIMARY KEY REFERENCES schools (id) ON DELETE CASCADE,
    title       TEXT NOT NULL,                       -- title line of the file
    imported_at TEXT NOT NULL
);
CREATE TABLE classes (
    id        INTEGER PRIMARY KEY,
    school_id INTEGER NOT NULL REFERENCES schools (id) ON DELETE CASCADE,
    name      TEXT NOT NULL,                         -- '5А', as the school writes it
    grade     INTEGER NOT NULL,
    position  INTEGER NOT NULL,                      -- order in the file
    UNIQUE (school_id, name)
);
-- Several rows with one class + weekday + lesson_no are parallel groups (or odd / even weeks).
CREATE TABLE lessons (
    id        INTEGER PRIMARY KEY,
    class_id  INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    weekday   INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),   -- 0 = Monday
    lesson_no INTEGER NOT NULL,
    starts    TEXT NOT NULL,                         -- '08:30', Europe/Kyiv
    ends      TEXT NOT NULL,
    subject   TEXT NOT NULL,
    parity    TEXT CHECK (parity IN ('odd', 'even')) -- NULL = every week
);
CREATE INDEX idx_lessons_class ON lessons (class_id, weekday, lesson_no);

-- Settings as one JSON document, validated by osvitni/settings/model.py. No row = defaults.
CREATE TABLE school_settings (
    school_id INTEGER PRIMARY KEY REFERENCES schools (id) ON DELETE CASCADE,
    data      TEXT NOT NULL
);
