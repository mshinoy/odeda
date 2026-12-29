-- Odeda schema.
--
-- Conventions:
--   * `day` columns are ISO dates (YYYY-MM-DD) in the athlete's local time.
--   * timestamps are ISO-8601 strings, UTC, with a trailing Z.
--   * every table that originates from a fetched payload keeps `raw_id` pointing at
--     the verbatim document it was normalised from, so re-parsing never needs re-fetching.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version     INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    applied_at  TEXT NOT NULL
);

-- ---------------------------------------------------------------------------
-- Raw-first archive
-- ---------------------------------------------------------------------------

-- Verbatim payloads. Nothing is ever discarded: fields we do not model still live here.
-- `ref_key` is the natural key for the payload (a date, an activity id, a filename).
-- `content_hash` makes re-ingest idempotent: an identical payload is not stored twice.
CREATE TABLE IF NOT EXISTS raw_documents (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    source        TEXT NOT NULL,          -- connect | export_zip | fitfile | seed
    endpoint      TEXT NOT NULL,          -- logical collection, e.g. 'sleep', 'activities'
    ref_key       TEXT NOT NULL,          -- date, activity id, or file name
    fetched_at    TEXT NOT NULL,
    content_hash  TEXT NOT NULL,
    payload       TEXT NOT NULL,          -- JSON text, verbatim
    UNIQUE (source, endpoint, ref_key, content_hash)
);
CREATE INDEX IF NOT EXISTS idx_raw_endpoint_ref ON raw_documents (endpoint, ref_key);

-- Per-endpoint incremental progress. Re-running a sync starts from `last_day`.
CREATE TABLE IF NOT EXISTS sync_watermark (
    endpoint     TEXT PRIMARY KEY,
    last_day     TEXT,                    -- most recent day successfully ingested
    last_run_at  TEXT,
    status       TEXT,                    -- ok | error | partial
    note         TEXT
);

-- ---------------------------------------------------------------------------
-- Activities
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS activities (
    activity_id        TEXT PRIMARY KEY,
    day                TEXT NOT NULL,     -- local date of start
    start_time_local   TEXT NOT NULL,
    start_time_utc     TEXT,
    activity_type      TEXT NOT NULL,     -- running | cycling | swimming | walking | strength | other
    activity_name      TEXT,
    distance_m         REAL,
    duration_s         REAL,              -- elapsed
    moving_time_s      REAL,
    avg_hr             REAL,
    max_hr             REAL,
    avg_speed_mps      REAL,              -- distance / moving time
    max_speed_mps      REAL,
    elevation_gain_m   REAL,
    calories           REAL,
    avg_cadence_spm    REAL,              -- steps/min for runs, rpm for bikes
    avg_power_w        REAL,
    training_effect_aerobic    REAL,
    training_effect_anaerobic  REAL,
    trimp              REAL,              -- computed at normalise time (Banister)
    raw_id             INTEGER REFERENCES raw_documents (id)
);
CREATE INDEX IF NOT EXISTS idx_activities_day ON activities (day);
CREATE INDEX IF NOT EXISTS idx_activities_type ON activities (activity_type);

-- Time in each HR zone, per activity. zone 1..5.
CREATE TABLE IF NOT EXISTS activity_hr_zones (
    activity_id  TEXT NOT NULL REFERENCES activities (activity_id) ON DELETE CASCADE,
    zone         INTEGER NOT NULL,
    seconds      REAL NOT NULL,
    PRIMARY KEY (activity_id, zone)
);

-- Per-activity sample stream (from FIT files, or synthesised by the seeder).
-- Sparse by design: only what a run analysis needs.
-- `lat`/`lon` are WGS-84 degrees and are NULL for indoor activities: every reader
-- must cope with a stream that has no position at all (treadmills, turbo, pool).
CREATE TABLE IF NOT EXISTS activity_samples (
    activity_id   TEXT NOT NULL REFERENCES activities (activity_id) ON DELETE CASCADE,
    elapsed_s     REAL NOT NULL,
    distance_m    REAL,
    hr            REAL,
    speed_mps     REAL,
    cadence_spm   REAL,
    power_w       REAL,
    altitude_m    REAL,
    lat           REAL,
    lon           REAL,
    -- Running dynamics, from a watch that records them (a Fenix 8 does, a Forerunner 245
    -- does not): NULL everywhere on an activity from one that does not. Units are
    -- Garmin's: milliseconds, centimetres, percent, a dimensionless factor, and metres
    -- per second for the grade-adjusted speed.
    gct_ms        REAL,
    vert_osc_cm   REAL,
    vert_ratio    REAL,
    stride_cm     REAL,
    impact_factor REAL,
    stamina_pct   REAL,
    gap_mps       REAL,
    PRIMARY KEY (activity_id, elapsed_s)
);
CREATE INDEX IF NOT EXISTS idx_samples_gps
    ON activity_samples (activity_id) WHERE lat IS NOT NULL;

-- The watch's own laps, as Garmin's /splits endpoint reports them. A structured workout
-- (4 min run / 1 min walk, say) gives one lap per step, tagged with the step's intensity,
-- so the intervals are what the watch timed, not something guessed from the stream.
-- `start_offset_s` is the lap's start in the activity's elapsed time, so a lap lines up
-- with `activity_samples.elapsed_s`. `intensity` is Garmin's: WARMUP, ACTIVE, REST,
-- RECOVERY, COOLDOWN, INTERVAL; NULL when the lap was a manual or auto lap.
-- `avg_cadence_spm` is steps per minute, as on `activities` (the stream stores half).
CREATE TABLE IF NOT EXISTS activity_laps (
    activity_id      TEXT NOT NULL REFERENCES activities (activity_id) ON DELETE CASCADE,
    lap_index        INTEGER NOT NULL,
    start_offset_s   REAL,
    duration_s       REAL,
    distance_m       REAL,
    intensity        TEXT,
    wkt_step_index   INTEGER,
    avg_hr           REAL,
    max_hr           REAL,
    avg_speed_mps    REAL,
    avg_cadence_spm  REAL,
    elevation_gain_m REAL,
    -- Per-lap power and running dynamics; NULL from a watch that does not record them.
    avg_power_w      REAL,
    norm_power_w     REAL,
    gct_ms           REAL,
    vert_osc_cm      REAL,
    stride_cm        REAL,
    vert_ratio       REAL,
    PRIMARY KEY (activity_id, lap_index)
);

-- The workout the watch ran, step by step: Garmin's /workouts endpoint for the activity.
-- `step_index` is what `activity_laps.wkt_step_index` points at. Durations are seconds
-- (TIME) or metres (DISTANCE); OPEN means "until the lap button". Targets keep Garmin's
-- encoding: SPEED low/high in m/s, CADENCE in steps/min, HEART_RATE either bpm in
-- low/high or a zone number in `target_value`; OPEN or NULL is no target. A repeat step
-- (`duration_type` REPEAT_*) goes back to step `duration_value`, `target_value` times.
CREATE TABLE IF NOT EXISTS activity_workout_steps (
    activity_id    TEXT NOT NULL REFERENCES activities (activity_id) ON DELETE CASCADE,
    workout_index  INTEGER NOT NULL,
    step_index     INTEGER NOT NULL,
    intensity      TEXT,
    duration_type  TEXT,
    duration_value REAL,
    target_type    TEXT,
    target_value   REAL,
    target_low     REAL,
    target_high    REAL,
    PRIMARY KEY (activity_id, workout_index, step_index)
);

-- Rolling best efforts extracted from sample streams (fastest window for a distance).
CREATE TABLE IF NOT EXISTS best_efforts (
    activity_id  TEXT NOT NULL REFERENCES activities (activity_id) ON DELETE CASCADE,
    distance_m   REAL NOT NULL,
    seconds      REAL NOT NULL,
    day          TEXT NOT NULL,
    PRIMARY KEY (activity_id, distance_m)
);
CREATE INDEX IF NOT EXISTS idx_best_efforts_dist ON best_efforts (distance_m, seconds);

-- ---------------------------------------------------------------------------
-- Daily wellness
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS sleep (
    day                TEXT PRIMARY KEY,  -- the calendar date the sleep ENDED on
    total_sleep_s      REAL,
    deep_s             REAL,
    light_s            REAL,
    rem_s              REAL,
    awake_s            REAL,
    sleep_score        REAL,
    overnight_hrv_ms   REAL,
    avg_respiration_brpm REAL,
    avg_spo2_pct       REAL,
    bedtime_local      TEXT,
    waketime_local     TEXT,
    raw_id             INTEGER REFERENCES raw_documents (id)
);

CREATE TABLE IF NOT EXISTS daily_wellness (
    day                   TEXT PRIMARY KEY,
    resting_hr            REAL,
    steps                 INTEGER,
    floors                INTEGER,
    calories_total        REAL,
    calories_active       REAL,
    intensity_minutes_mod INTEGER,
    intensity_minutes_vig INTEGER,
    stress_avg            REAL,
    stress_max            REAL,
    bb_high               INTEGER,   -- Body Battery
    bb_low                INTEGER,
    bb_charged            INTEGER,
    bb_drained            INTEGER,
    raw_id                INTEGER REFERENCES raw_documents (id)
);

CREATE TABLE IF NOT EXISTS hrv_daily (
    day             TEXT PRIMARY KEY,
    last_night_avg  REAL,
    last_night_5min_high REAL,
    weekly_avg      REAL,      -- Garmin's own 7-day baseline
    baseline_low    REAL,
    baseline_high   REAL,
    status          TEXT,      -- BALANCED | UNBALANCED | LOW | POOR
    raw_id          INTEGER REFERENCES raw_documents (id)
);

CREATE TABLE IF NOT EXISTS fitness (
    day                TEXT PRIMARY KEY,
    vo2max_run         REAL,
    vo2max_cycle       REAL,
    training_status    TEXT,   -- PRODUCTIVE | MAINTAINING | PEAKING | OVERREACHING | ...
    training_readiness INTEGER,
    acute_load         REAL,   -- Garmin's own, when exposed
    chronic_load       REAL,
    raw_id             INTEGER REFERENCES raw_documents (id)
);

CREATE TABLE IF NOT EXISTS body_composition (
    day           TEXT PRIMARY KEY,
    weight_kg     REAL,
    body_fat_pct  REAL,
    bmi           REAL,
    raw_id        INTEGER REFERENCES raw_documents (id)
);

-- Convenience view: one row per day with everything joined, for the trend engine.
-- Dropped first so a changed definition reaches a database that already has the view;
-- the script only runs when the schema fingerprint changes.
DROP VIEW IF EXISTS v_daily;
CREATE VIEW v_daily AS
SELECT d.day                       AS day,
       d.resting_hr                AS resting_hr,
       d.steps                     AS steps,
       -- Garmin writes -1 for "no stress reading". Left in, it plots as a flat line at
       -- the bottom of the chart and drags the baseline down with it.
       CASE WHEN d.stress_avg >= 0 THEN d.stress_avg END AS stress_avg,
       d.bb_high                   AS bb_high,
       d.bb_low                    AS bb_low,
       d.bb_charged                AS bb_charged,
       d.bb_drained                AS bb_drained,
       s.total_sleep_s             AS total_sleep_s,
       s.sleep_score               AS sleep_score,
       s.deep_s                    AS deep_s,
       s.rem_s                     AS rem_s,
       h.last_night_avg            AS hrv,
       h.status                    AS hrv_status,
       f.vo2max_run                AS vo2max_run,
       f.training_status           AS training_status,
       f.training_readiness        AS training_readiness,
       b.weight_kg                 AS weight_kg
FROM daily_wellness d
LEFT JOIN sleep s            ON s.day = d.day
LEFT JOIN hrv_daily h        ON h.day = d.day
LEFT JOIN fitness f          ON f.day = d.day
LEFT JOIN body_composition b ON b.day = d.day;

-- ---------------------------------------------------------------------------
-- User edits (v2)
-- ---------------------------------------------------------------------------

-- Every user correction lives here, NEVER in `activities`. A sync rewrites
-- `activities` freely; the read path is the generated `v_activities` view, which
-- resolves COALESCE(override, garmin_value) per field. That is what makes edits
-- survive a re-sync.
--
-- `value` is TEXT for every field; `value_type` says how to cast it back
-- (text | real | int | bool). `garmin_value_at_edit` snapshots what Garmin said
-- when the edit was made, so "revert to Garmin value" is always possible even if
-- the field is user-only (then it is NULL and revert means delete the row).
CREATE TABLE IF NOT EXISTS overrides (
    activity_id          TEXT NOT NULL REFERENCES activities (activity_id) ON DELETE CASCADE,
    field                TEXT NOT NULL,
    value                TEXT,
    value_type           TEXT NOT NULL DEFAULT 'text',
    garmin_value_at_edit TEXT,
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL,
    PRIMARY KEY (activity_id, field)
);
CREATE INDEX IF NOT EXISTS idx_overrides_field ON overrides (field, activity_id);

-- ---------------------------------------------------------------------------
-- Gear (v2)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS gear (
    gear_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    kind                TEXT NOT NULL,          -- shoe | bike | strap | other
    brand               TEXT,
    model               TEXT,
    nickname            TEXT,                   -- what the user actually calls it
    purchase_date       TEXT,                   -- ISO date
    initial_distance_m  REAL NOT NULL DEFAULT 0,-- mileage already on it before tracking
    retirement_distance_m REAL,                 -- warn/retire threshold; NULL = no limit
    retired             INTEGER NOT NULL DEFAULT 0,
    notes               TEXT,
    photo_path          TEXT,
    source              TEXT NOT NULL DEFAULT 'manual',  -- manual | garmin
    garmin_uuid         TEXT,                   -- so a Garmin import does not duplicate
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    UNIQUE (garmin_uuid)
);
CREATE INDEX IF NOT EXISTS idx_gear_kind ON gear (kind, retired);

-- Many-to-many: a ride can have a bike AND a HR strap; a run has shoes.
-- `source` distinguishes a deliberate user assignment from one Garmin supplied or
-- a default rule applied — user assignments are never overwritten by a sync.
CREATE TABLE IF NOT EXISTS activity_gear (
    activity_id  TEXT NOT NULL REFERENCES activities (activity_id) ON DELETE CASCADE,
    gear_id      INTEGER NOT NULL REFERENCES gear (gear_id) ON DELETE CASCADE,
    source       TEXT NOT NULL DEFAULT 'manual', -- manual | garmin | default_rule
    assigned_at  TEXT NOT NULL,
    PRIMARY KEY (activity_id, gear_id)
);
CREATE INDEX IF NOT EXISTS idx_activity_gear_gear ON activity_gear (gear_id);

-- Default gear per activity type. Applied to NEW activities only, never
-- retrospectively — retrospective changes are the user's bulk-reassign action.
CREATE TABLE IF NOT EXISTS gear_defaults (
    activity_type  TEXT NOT NULL,
    gear_id        INTEGER NOT NULL REFERENCES gear (gear_id) ON DELETE CASCADE,
    created_at     TEXT NOT NULL,
    PRIMARY KEY (activity_type, gear_id)
);

-- ---------------------------------------------------------------------------
-- Gear service (v18): what each part of a bike needs, and what was done
-- ---------------------------------------------------------------------------

-- One row per thing to look after on a gear item (chain, tyres, a drivetrain clean).
-- `base_*` is where counting starts when nothing has been logged yet; once a service is
-- logged the last service is what counts, so deleting a log entry cannot lose the start.
CREATE TABLE IF NOT EXISTS gear_service_items (
    item_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    gear_id          INTEGER NOT NULL REFERENCES gear (gear_id) ON DELETE CASCADE,
    part             TEXT NOT NULL,          -- chain | cassette | tyres | ... | other
    name             TEXT NOT NULL,
    action           TEXT NOT NULL DEFAULT 'service', -- replace | service | check
    interval_m       REAL,                   -- NULL = no distance interval
    interval_days    INTEGER,                -- NULL = no time interval
    base_on          TEXT NOT NULL,          -- ISO date counting starts
    base_odometer_m  REAL NOT NULL,          -- gear odometer (metres) on that date
    wear_warn        REAL,                   -- measured wear (%) that warns
    wear_limit       REAL,                   -- measured wear (%) that means replace
    notes            TEXT,
    active           INTEGER NOT NULL DEFAULT 1,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_gear_service_items_gear ON gear_service_items (gear_id, active);

-- The log: a service done, a measurement (chain wear) or a plain note (a spoke).
CREATE TABLE IF NOT EXISTS gear_service_log (
    log_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    gear_id       INTEGER NOT NULL REFERENCES gear (gear_id) ON DELETE CASCADE,
    item_id       INTEGER REFERENCES gear_service_items (item_id) ON DELETE SET NULL,
    kind          TEXT NOT NULL DEFAULT 'service', -- service | measurement | note
    done_on       TEXT NOT NULL,
    odometer_m    REAL NOT NULL,                   -- gear odometer on that date
    part          TEXT,
    name          TEXT NOT NULL,
    value         REAL,                            -- a measurement's reading (wear %)
    cost          REAL,
    note          TEXT,
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_gear_service_log_gear ON gear_service_log (gear_id, done_on);
CREATE INDEX IF NOT EXISTS idx_gear_service_log_item ON gear_service_log (item_id, done_on);

-- ---------------------------------------------------------------------------
-- Routes (v2)
-- ---------------------------------------------------------------------------

-- A cluster of activities that follow substantially the same path.
-- `signature` is the downsampled, grid-snapped track used for matching;
-- `points` is the representative polyline (JSON [[lat,lon,alt,dist_m], ...]).
-- `pinned` is set when the user has renamed/merged/split it: clustering must not
-- silently undo a human decision.
CREATE TABLE IF NOT EXISTS routes (
    route_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL,
    activity_type  TEXT NOT NULL,
    signature      TEXT NOT NULL,
    points         TEXT NOT NULL,
    distance_m     REAL NOT NULL,
    elevation_gain_m REAL,
    start_lat      REAL NOT NULL,
    start_lon      REAL NOT NULL,
    end_lat        REAL NOT NULL,
    end_lon        REAL NOT NULL,
    centroid_lat   REAL NOT NULL,
    centroid_lon   REAL NOT NULL,
    is_loop        INTEGER NOT NULL DEFAULT 0,
    pinned         INTEGER NOT NULL DEFAULT 0,  -- user renamed / merged / split it
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_routes_type ON routes (activity_type);

CREATE TABLE IF NOT EXISTS route_members (
    activity_id  TEXT PRIMARY KEY REFERENCES activities (activity_id) ON DELETE CASCADE,
    route_id     INTEGER NOT NULL REFERENCES routes (route_id) ON DELETE CASCADE,
    match_score  REAL,                          -- 0..1 path overlap at assignment time
    assigned     TEXT NOT NULL DEFAULT 'auto',  -- auto | manual
    assigned_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_route_members_route ON route_members (route_id);

-- Per-attempt, per-segment splits along a route. Recomputed when membership
-- changes; cached here because the aggregation is over every attempt ever.
CREATE TABLE IF NOT EXISTS route_segment_efforts (
    route_id     INTEGER NOT NULL REFERENCES routes (route_id) ON DELETE CASCADE,
    activity_id  TEXT NOT NULL REFERENCES activities (activity_id) ON DELETE CASCADE,
    seg_index    INTEGER NOT NULL,
    start_m      REAL NOT NULL,
    end_m        REAL NOT NULL,
    seconds      REAL,
    speed_mps    REAL,
    avg_hr       REAL,
    avg_cadence_spm REAL,
    gradient_pct REAL,
    PRIMARY KEY (route_id, activity_id, seg_index)
);
CREATE INDEX IF NOT EXISTS idx_segment_efforts_seg ON route_segment_efforts (route_id, seg_index);

-- ---------------------------------------------------------------------------
-- App state (v2): sync progress, auth sessions, key/value settings
-- ---------------------------------------------------------------------------

-- Single row per job name. The UI polls /api/sync/status; a backfill checkpoints
-- here after every activity so an interrupted run can report where it stopped.
CREATE TABLE IF NOT EXISTS sync_status (
    job          TEXT PRIMARY KEY,      -- 'backfill' | 'sync'
    state        TEXT NOT NULL,         -- idle | running | done | error | cancelled
    phase        TEXT,                  -- human-readable current step
    done         INTEGER NOT NULL DEFAULT 0,
    total        INTEGER,
    started_at   TEXT,
    updated_at   TEXT,
    finished_at  TEXT,
    eta_s        REAL,
    message      TEXT,
    cursor       TEXT                   -- JSON resume cursor
);

CREATE TABLE IF NOT EXISTS app_settings (
    key         TEXT PRIMARY KEY,
    value       TEXT,
    updated_at  TEXT NOT NULL
);

-- Session cookies live on the volume so a container restart does not log the
-- user out. `token_hash` only — the raw token is never stored.
CREATE TABLE IF NOT EXISTS sessions (
    token_hash  TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    label       TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions (expires_at);

-- ---------------------------------------------------------------------------
-- Training plan (v3): what was prescribed, and what fulfilled it
-- ---------------------------------------------------------------------------

-- A subscribed calendar. `url` is a *secret* — anyone holding a Google private
-- iCal address can read the whole calendar — so it is masked everywhere it leaves
-- the API and must never reach a log line.
CREATE TABLE IF NOT EXISTS plan_sources (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    kind           TEXT NOT NULL,          -- 'ics'
    url            TEXT NOT NULL,
    label          TEXT,
    etag           TEXT,                   -- for If-None-Match; a 304 is a good no-op run
    last_modified  TEXT,
    last_fetch_at  TEXT,
    last_error     TEXT,
    enabled        INTEGER NOT NULL DEFAULT 1,
    -- The day this training block began. NULL means "whatever the calendar holds",
    -- which is right for a calendar kept only for training and wrong for a general one:
    -- a weekly club run that has sat in it for years would otherwise backfill the plan
    -- with sessions nobody ever prescribed.
    start_day      TEXT,
    UNIQUE (kind, url)
);

-- One prescribed session. Identified the way iCalendar identifies it: `uid` names the
-- event or the series, and `recurrence_id` names one instance within a series — which
-- is what lets a single weekly rule hold a different prescription each week, and lets
-- one instance be moved or cancelled without touching its siblings.
--
-- `withdrawn_at` is the point of this table rather than a soft-delete habit. A series
-- deleted in the calendar takes its past instances with it (that is what Google does),
-- so a table that mirrored the feed would quietly rewrite finished weeks and move an
-- adherence number that was already earned. A row that leaves the feed is stamped and
-- kept; a past week is always judged against what was prescribed at the time.
-- A plan the owner follows, brought in as a pasted table (T141). While it is active it is
-- the main focus: for the sports it covers, its sessions are what is judged between
-- `start_day` and `end_day`, and the calendar's sessions of those sports in that window
-- are set aside. Every other sport is still judged from the calendar. Its sessions are
-- ordinary `plan_sessions` rows with `plan_id` set. Stopping it, or reaching `end_day`,
-- hands the calendar back. Nothing is ever deleted: stopped plans keep their rows.
CREATE TABLE IF NOT EXISTS plans (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT NOT NULL,
    sports           TEXT NOT NULL,          -- JSON list of the plan's sports, e.g. ["running","cross"]
    weeks            INTEGER NOT NULL,       -- how long the plan is
    week1_monday     TEXT NOT NULL,          -- the Monday week 1 falls on, so "week 5 of 12" is a sum
    start_day        TEXT NOT NULL,          -- takes over from this day (D31)
    end_day          TEXT NOT NULL,          -- the plan's last session; the calendar returns after it
    goal_day         TEXT,                   -- its goal race, normally the last race in the plan
    goal_name        TEXT,
    goal_distance_m  REAL,
    layout           TEXT NOT NULL,          -- JSON: the plan's weekday -> the owner's weekday
    status           TEXT NOT NULL DEFAULT 'active',   -- active | stopped
    created_at       TEXT NOT NULL,
    stopped_at       TEXT,
    raw_id           INTEGER REFERENCES raw_documents (id)
);

CREATE TABLE IF NOT EXISTS plan_sessions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    -- Nullable, and SET NULL rather than CASCADE: unsubscribing from a calendar must
    -- not delete the record of what it prescribed, which is the whole reason this
    -- table keeps withdrawn rows. A session whose source is gone is an orphan with a
    -- history, not a row to collect.
    source_id           INTEGER REFERENCES plan_sources (id) ON DELETE SET NULL,
    uid                 TEXT NOT NULL,      -- iCalendar UID
    recurrence_id       TEXT NOT NULL,      -- RECURRENCE-ID, or the expanded instance's date
    day                 TEXT NOT NULL,      -- local date, same basis as activities.day
    start_local         TEXT,               -- ISO-8601 local, null for an all-day event
    end_local           TEXT,
    sport               TEXT,               -- running | cycling | strength | rest | other
    kind                TEXT,               -- easy | long | quality | cross | gym | rest | race
    planned_min_m       REAL,               -- a range sets both; a single value sets both equal
    planned_max_m       REAL,
    planned_duration_s  REAL,
    title               TEXT,
    description         TEXT,
    optional            INTEGER NOT NULL DEFAULT 0,  -- `(optional)`; owed nothing, scored nothing
    plan_id             INTEGER,            -- the plan (a pasted table) it belongs to; NULL for the calendar's
    alt_cross           INTEGER NOT NULL DEFAULT 0,  -- a cross session may stand in ("run or cross")
    recurring           INTEGER NOT NULL DEFAULT 0,  -- an instance of an RRULE series
    parse_source        TEXT,               -- hint | week-note | title: which layer decided
    parse_status        TEXT NOT NULL,      -- pending | ok | unparsed | unsupported_rrule
    withdrawn_at        TEXT,               -- set when it leaves the feed; never deleted
    raw_id              INTEGER REFERENCES raw_documents (id),
    location            TEXT,               -- the event's LOCATION, as the calendar words it
    tzid                TEXT,               -- the zone its DTSTART names (not for UTC or floating times)
    geo_lat             REAL,               -- its GEO point, when it states one
    geo_lon             REAL,
    UNIQUE (source_id, uid, recurrence_id)
);
CREATE INDEX IF NOT EXISTS idx_plan_sessions_day ON plan_sessions (day);
CREATE INDEX IF NOT EXISTS idx_plan_sessions_live ON plan_sessions (withdrawn_at, day);

-- Which activity fulfilled which prescribed session. Only decisions the owner made by
-- hand are stored: `auto` rows are the matcher's own output, rewritten on every run so
-- that retyping an activity moves its match with it.
--
-- The UNIQUE on `activity_id` is load-bearing: without it one long run could satisfy
-- both Thursday and Friday and hand out an adherence number nobody earned.
CREATE TABLE IF NOT EXISTS plan_links (
    plan_session_id  INTEGER NOT NULL REFERENCES plan_sessions (id) ON DELETE CASCADE,
    activity_id      TEXT REFERENCES activities (activity_id),
    link_type        TEXT NOT NULL,         -- auto | manual | ignored
    score            REAL,
    linked_at        TEXT NOT NULL,
    PRIMARY KEY (plan_session_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_plan_links_activity
    ON plan_links (activity_id) WHERE activity_id IS NOT NULL;

-- The owner's changes to a calendar session: moved to another day, or asked for a
-- different distance. They live here and not on `plan_sessions` because a sync rewrites
-- that row's day, title and parse every time it reads the feed; a correction written
-- there would last until the next sync. A row here is read on top of the session and
-- never touched by one. Deleting the row is the undo.
CREATE TABLE IF NOT EXISTS plan_edits (
    plan_session_id  INTEGER PRIMARY KEY REFERENCES plan_sessions (id) ON DELETE CASCADE,
    day              TEXT,       -- moved to this day; NULL keeps the calendar's
    planned_m        REAL,       -- asked distance in metres; NULL keeps the calendar's
    edited_at        TEXT NOT NULL
);

-- A path the owner drew across a recording gap (T87), when no other ride covers it or the
-- guess from the others is wrong. A gap is told apart by the elapsed second its last
-- recorded sample is at, which a sync does not change. `points` is a JSON list of
-- [lat, lon] waypoints between the gap's two recorded ends; the ends are not stored, they
-- come from the track. Like the estimate it is never counted in the activity's totals,
-- and deleting the row is the undo.
CREATE TABLE IF NOT EXISTS gap_paths (
    activity_id       TEXT NOT NULL REFERENCES activities (activity_id) ON DELETE CASCADE,
    before_elapsed_s  REAL NOT NULL,
    points            TEXT NOT NULL,
    drawn_at          TEXT NOT NULL,
    PRIMARY KEY (activity_id, before_elapsed_s)
);

-- The weather an outdoor activity was done in, one row per activity, taken once from
-- Open-Meteo and never asked for again. Every figure is the average over the hours the
-- activity ran (weighted by how much of each hour it covered) at its first GPS fix;
-- `wind_dir_deg` is the direction the wind blows FROM, 0 = north, a vector mean weighted
-- by speed; `gust_kmh` is the highest hour's. `source` is `archive` (the ERA5 reanalysis,
-- final) or `forecast` (the recent past from the forecast models, which the archive
-- replaces about a week later). Nothing here is Garmin's: the watch sync carries no weather.
CREATE TABLE IF NOT EXISTS activity_weather (
    activity_id    TEXT PRIMARY KEY REFERENCES activities (activity_id) ON DELETE CASCADE,
    fetched_at     TEXT NOT NULL,
    source         TEXT NOT NULL,         -- archive | forecast
    lat            REAL NOT NULL,
    lon            REAL NOT NULL,
    temp_c         REAL,
    feels_like_c   REAL,
    humidity_pct   REAL,
    dew_point_c    REAL,
    wind_kmh       REAL,
    wind_dir_deg   REAL,
    gust_kmh       REAL,
    precip_mm      REAL,
    cloud_pct      REAL
);


-- What a watch with running power and dynamics says about a whole run: one row per
-- activity, written only when the summary carries at least one of these. The stream
-- holds the same measures second by second. Power time in zone is seconds in Garmin's
-- own power zones 1-5; `te_label` is Garmin's classification ("AEROBIC_BASE").
CREATE TABLE IF NOT EXISTS activity_running_summary (
    activity_id   TEXT PRIMARY KEY REFERENCES activities (activity_id) ON DELETE CASCADE,
    avg_power_w   REAL,
    norm_power_w  REAL,
    max_power_w   REAL,
    gct_ms        REAL,
    vert_osc_cm   REAL,
    vert_ratio    REAL,
    stride_cm     REAL,
    gap_mps       REAL,
    training_load REAL,
    te_label      TEXT,
    power_z1_s    REAL,
    power_z2_s    REAL,
    power_z3_s    REAL,
    power_z4_s    REAL,
    power_z5_s    REAL,
    bb_change     REAL
);


-- Garmin's run/walk detection: the stretches of a run it labels RWD_RUN, RWD_WALK or
-- RWD_STAND, from its typed-splits document. Exists for runs from every watch. Offsets are
-- seconds from the activity start, so a stretch lines up with `activity_samples.elapsed_s`.
CREATE TABLE IF NOT EXISTS activity_run_walk (
    activity_id     TEXT NOT NULL REFERENCES activities (activity_id) ON DELETE CASCADE,
    split_index     INTEGER NOT NULL,
    split_type      TEXT NOT NULL,
    start_offset_s  REAL,
    duration_s      REAL,
    distance_m      REAL,
    avg_speed_mps   REAL,
    avg_hr          REAL,
    avg_cadence_spm REAL,
    avg_power_w     REAL,
    PRIMARY KEY (activity_id, split_index)
);


-- Garmin's own scores, one row per day, kept apart from Odeda's so the two can be compared.
-- Every column is NULL when Garmin did not give it that day or the watch does not produce
-- it. Race predictions are seconds; load figures are Garmin's own scale.
CREATE TABLE IF NOT EXISTS garmin_scores (
    day                    TEXT PRIMARY KEY,
    race_5k_s              REAL,
    race_10k_s             REAL,
    race_half_s            REAL,
    race_marathon_s        REAL,
    endurance_score        INTEGER,
    endurance_class        INTEGER,
    ftp_run_w              REAL,
    lthr_bpm               REAL,
    heat_accl_pct          REAL,
    fitness_age            REAL,
    impact_load            REAL,
    tolerance_load         REAL,
    readiness_level        TEXT,
    readiness_feedback     TEXT,
    recovery_time_min      REAL,
    readiness_sleep_pct    REAL,
    readiness_hrv_pct      REAL,
    readiness_stress_pct   REAL,
    readiness_acwr_pct     REAL,
    readiness_recovery_pct REAL,
    load_aero_low          REAL,
    load_aero_low_min      REAL,
    load_aero_low_max      REAL,
    load_aero_high         REAL,
    load_aero_high_min     REAL,
    load_aero_high_max     REAL,
    load_anaerobic         REAL,
    load_anaerobic_min     REAL,
    load_anaerobic_max     REAL,
    balance_feedback       TEXT,
    acwr                   REAL,
    acwr_status            TEXT,
    -- Sleep, from the sleep document of the night that ended on `day`: how long Garmin says
    -- the NEXT night should be (minutes), its baseline, why it moved, the bedtime it
    -- recommends (minutes after midnight, local) and whether its optimal window is learned.
    sleep_need_min         REAL,
    sleep_baseline_min     REAL,
    sleep_need_feedback    TEXT,
    bedtime_from_min       REAL,
    bedtime_to_min         REAL,
    sleep_window_status    TEXT,
    -- Body Battery's end-of-day verdict (its level and a short reason).
    bb_level               TEXT,
    bb_feedback            TEXT
);


-- What Garmin says moved Body Battery: one row per event it lists for a day (an activity,
-- mostly), with the points it cost or gave. Only the Fenix 8 era lists these.
CREATE TABLE IF NOT EXISTS body_battery_events (
    day             TEXT NOT NULL,
    event_start_utc TEXT NOT NULL,
    event_type      TEXT NOT NULL,
    activity_id     TEXT,
    activity_name   TEXT,
    impact          REAL,
    duration_s      REAL,
    feedback        TEXT,
    PRIMARY KEY (day, event_start_utc, event_type)
);


-- Which watch recorded each activity (Garmin's `deviceId`), and what each watch is called.
-- A watch that is no longer registered keeps its id and has no name.
CREATE TABLE IF NOT EXISTS activity_devices (
    activity_id TEXT PRIMARY KEY REFERENCES activities (activity_id) ON DELETE CASCADE,
    device_id   INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_activity_devices_device ON activity_devices (device_id);
CREATE TABLE IF NOT EXISTS devices (
    device_id INTEGER PRIMARY KEY,
    name      TEXT,
    model     TEXT
);


-- Garmin's heart-rate zone setup, one row each time it changed (per sport; "DEFAULT" is the
-- account-wide one). `since_day` is the day Odeda first SAW the setup, not the day Garmin
-- changed it: Garmin does not date it. A zone's floor is its lowest bpm; zone 5 runs to max.
CREATE TABLE IF NOT EXISTS hr_zone_settings (
    sport        TEXT NOT NULL,
    since_day    TEXT NOT NULL,
    method       TEXT,
    max_hr       REAL,
    resting_hr   REAL,
    lthr_bpm     REAL,
    zone1_floor  REAL,
    zone2_floor  REAL,
    zone3_floor  REAL,
    zone4_floor  REAL,
    zone5_floor  REAL,
    resting_auto INTEGER,
    PRIMARY KEY (sport, since_day)
);

-- ---------------------------------------------------------------------------
-- Lab results (T196)
-- ---------------------------------------------------------------------------

-- The athlete's own blood tests and the like, typed or loaded from a CSV. No sync writes
-- here, so nothing has a `raw_id`. `value_text` is the result as written ("<0.1", "Negative");
-- `value` is its number when it is one. `reference` is the lab's range as printed.
CREATE TABLE IF NOT EXISTS lab_results (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    day         TEXT NOT NULL,
    test        TEXT NOT NULL COLLATE NOCASE,
    value_text  TEXT NOT NULL,
    value       REAL,
    unit        TEXT NOT NULL DEFAULT '',
    reference   TEXT NOT NULL DEFAULT '',
    source      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    UNIQUE (test, day)
);

-- The athlete's own line for a test: kind 'max' is "under", 'min' is "over".
CREATE TABLE IF NOT EXISTS lab_targets (
    test        TEXT PRIMARY KEY COLLATE NOCASE,
    kind        TEXT NOT NULL CHECK (kind IN ('max', 'min')),
    value       REAL NOT NULL,
    unit        TEXT NOT NULL DEFAULT '',
    updated_at  TEXT NOT NULL
);

-- The report a date's results came from, as the file itself, so a backup carries it.
CREATE TABLE IF NOT EXISTS lab_reports (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    day           TEXT NOT NULL,
    filename      TEXT NOT NULL,
    content_type  TEXT NOT NULL,
    size          INTEGER NOT NULL,
    sha256        TEXT NOT NULL,
    data          BLOB NOT NULL,
    added_at      TEXT NOT NULL,
    UNIQUE (day, sha256)
);
