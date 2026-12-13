-- AI-052-PS-103: SQLite Database Schema

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tutors (
    tutor_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    subjects TEXT NOT NULL,         -- JSON array of normalized subject names
    grade_bands TEXT NOT NULL,      -- JSON array of grade bands ("1-5", "6-8", "9-10", "11-12")
    languages TEXT NOT NULL,        -- JSON array of languages
    hourly_rate TEXT NOT NULL,      -- Decimal string
    weekly_availability TEXT NOT NULL, -- JSON array of {day, start, end}
    rating TEXT NOT NULL DEFAULT '5.00',
    reliability_score TEXT NOT NULL DEFAULT '5.00',
    rating_count INTEGER NOT NULL DEFAULT 0,
    is_demoted INTEGER NOT NULL DEFAULT 0,
    demotion_direct_sessions_completed INTEGER NOT NULL DEFAULT 0,
    is_suspended INTEGER NOT NULL DEFAULT 0,
    suspended_until TEXT,           -- ISO datetime or NULL
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS students (
    student_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    grade INTEGER NOT NULL,
    preferred_language TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS packages (
    package_id TEXT PRIMARY KEY,
    student_id TEXT NOT NULL,
    tutor_id TEXT NOT NULL,
    pack_size INTEGER NOT NULL,
    discount_rate TEXT NOT NULL,
    purchased_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    sessions_remaining INTEGER NOT NULL,
    status TEXT NOT NULL,
    FOREIGN KEY (student_id) REFERENCES students(student_id),
    FOREIGN KEY (tutor_id) REFERENCES tutors(tutor_id)
);

CREATE TABLE IF NOT EXISTS coupons (
    coupon_id TEXT PRIMARY KEY,
    student_id TEXT NOT NULL,
    discount_rate TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    source_session_id TEXT,
    is_used INTEGER NOT NULL DEFAULT 0,
    used_session_id TEXT,
    FOREIGN KEY (student_id) REFERENCES students(student_id)
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    request_id TEXT,
    student_id TEXT NOT NULL,
    tutor_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    grade_band TEXT NOT NULL,
    language TEXT NOT NULL,
    scheduled_start TEXT NOT NULL,
    scheduled_end TEXT NOT NULL,
    duration_minutes INTEGER NOT NULL,
    status TEXT NOT NULL,
    booking_type TEXT NOT NULL DEFAULT 'MATCHED',
    package_id TEXT,
    coupon_id TEXT,
    base_price TEXT NOT NULL,
    package_discount_amount TEXT NOT NULL DEFAULT '0.00',
    surge_applied INTEGER NOT NULL DEFAULT 0,
    surge_amount TEXT NOT NULL DEFAULT '0.00',
    coupon_discount_amount TEXT NOT NULL DEFAULT '0.00',
    final_price TEXT NOT NULL,
    refund_amount TEXT NOT NULL DEFAULT '0.00',
    penalty_amount TEXT NOT NULL DEFAULT '0.00',
    reschedule_chain_id TEXT,
    free_reschedule_count INTEGER NOT NULL DEFAULT 0,
    match_score TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (student_id) REFERENCES students(student_id),
    FOREIGN KEY (tutor_id) REFERENCES tutors(tutor_id)
);

CREATE TABLE IF NOT EXISTS match_decisions (
    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL,
    student_id TEXT NOT NULL,
    selected_tutor_id TEXT,
    eligible_tutor_ids TEXT NOT NULL, -- JSON array
    match_score TEXT,
    surge_applied INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,             -- MATCHED or UNMATCHED
    reason TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ratings (
    rating_id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL UNIQUE,
    tutor_id TEXT NOT NULL,
    student_id TEXT NOT NULL,
    score INTEGER NOT NULL,
    rated_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(session_id),
    FOREIGN KEY (tutor_id) REFERENCES tutors(tutor_id)
);

CREATE TABLE IF NOT EXISTS reliability_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    tutor_id TEXT NOT NULL,
    session_id TEXT,
    previous_score TEXT NOT NULL,
    delta TEXT NOT NULL,
    new_score TEXT NOT NULL,
    reason TEXT NOT NULL,
    logged_at TEXT NOT NULL,
    FOREIGN KEY (tutor_id) REFERENCES tutors(tutor_id)
);

CREATE TABLE IF NOT EXISTS tutor_cancellations (
    cancellation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    tutor_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    cancelled_at TEXT NOT NULL,
    hours_before REAL NOT NULL,
    is_under_6h INTEGER NOT NULL DEFAULT 0,
    penalty_amount TEXT NOT NULL DEFAULT '0.00',
    FOREIGN KEY (tutor_id) REFERENCES tutors(tutor_id),
    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
);

CREATE TABLE IF NOT EXISTS processed_events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    processed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payouts (
    payout_id TEXT PRIMARY KEY,
    tutor_id TEXT NOT NULL,
    week_start TEXT NOT NULL,
    week_end TEXT NOT NULL,
    payout_date TEXT NOT NULL,
    completed_sessions INTEGER NOT NULL,
    commission_rate TEXT NOT NULL,
    gross_earnings TEXT NOT NULL,
    commission_amount TEXT NOT NULL,
    penalties_amount TEXT NOT NULL,
    carried_forward_in TEXT NOT NULL DEFAULT '0.00',
    eligible_payout_before_tds TEXT NOT NULL,
    tds_amount TEXT NOT NULL DEFAULT '0.00',
    net_payout TEXT NOT NULL,
    carried_forward_out TEXT NOT NULL DEFAULT '0.00',
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (tutor_id, week_start),
    FOREIGN KEY (tutor_id) REFERENCES tutors(tutor_id)
);
