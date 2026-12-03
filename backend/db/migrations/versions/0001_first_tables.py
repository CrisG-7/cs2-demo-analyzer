"""第一版的 14 张表、索引和初始配置

字段、约束、外键删除行为和索引以 docs/facts/database-schema.md 为准。

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# 每张表都有的字段。时间统一为毫秒加 Z，例如 2026-12-03T10:00:00.123Z。
ID = "id INTEGER PRIMARY KEY AUTOINCREMENT"
CREATED_AT = "created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))"

# users 和 invite_codes 互相引用：SQLite 允许先引用还没建的表，所以先建 users。
TABLES = {
    "users": f"""
        {ID},
        {CREATED_AT},
        email TEXT NOT NULL UNIQUE CHECK (email = lower(email)),
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'player' CHECK (role IN ('player', 'admin')),
        status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
        diamond_balance INTEGER NOT NULL DEFAULT 0 CHECK (diamond_balance >= 0),
        invite_code_id INTEGER REFERENCES invite_codes (id),
        failed_logins INTEGER NOT NULL DEFAULT 0,
        locked_until TEXT,
        last_login_at TEXT,
        locale TEXT NOT NULL DEFAULT 'zh' CHECK (locale IN ('zh', 'en'))
    """,
    "invite_codes": f"""
        {ID},
        {CREATED_AT},
        code TEXT NOT NULL UNIQUE,
        bonus_diamonds INTEGER NOT NULL DEFAULT 0 CHECK (bonus_diamonds >= 0),
        max_uses INTEGER NOT NULL DEFAULT 1 CHECK (max_uses >= 1),
        used_count INTEGER NOT NULL DEFAULT 0,
        expires_at TEXT,
        status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'revoked')),
        note TEXT,
        created_by INTEGER NOT NULL REFERENCES users (id),
        CHECK (used_count <= max_uses)
    """,
    "sessions": f"""
        token_hash TEXT NOT NULL PRIMARY KEY,
        {CREATED_AT},
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        expires_at TEXT NOT NULL,
        last_seen_at TEXT
    """,
    "memberships": f"""
        {ID},
        {CREATED_AT},
        user_id INTEGER NOT NULL REFERENCES users (id),
        plan TEXT NOT NULL DEFAULT 'member',
        source TEXT NOT NULL CHECK (source IN ('admin_grant', 'purchase')),
        starts_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        granted_by INTEGER REFERENCES users (id),
        ended_by INTEGER REFERENCES users (id),
        note TEXT,
        CHECK (expires_at > starts_at)
    """,
    "matches": f"""
        {ID},
        {CREATED_AT},
        public_id TEXT NOT NULL UNIQUE,
        user_id INTEGER NOT NULL REFERENCES users (id),
        status TEXT NOT NULL DEFAULT 'uploaded' CHECK (status IN (
            'uploaded', 'reading_roster', 'awaiting_team', 'parsing', 'parsed', 'failed', 'expired'
        )),
        original_filename TEXT NOT NULL,
        file_size INTEGER NOT NULL,
        map_name TEXT,
        raw_path TEXT,
        parquet_dir TEXT,
        overview_json TEXT,
        failure_reason TEXT,
        expires_at TEXT NOT NULL
    """,
    "match_teams": f"""
        {ID},
        {CREATED_AT},
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        team_key TEXT NOT NULL CHECK (team_key IN ('A', 'B')),
        name TEXT NOT NULL,
        final_score INTEGER,
        UNIQUE (match_id, team_key)
    """,
    "match_players": f"""
        {ID},
        {CREATED_AT},
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        team_id INTEGER NOT NULL REFERENCES match_teams (id),
        steam_id TEXT NOT NULL,
        name TEXT NOT NULL,
        UNIQUE (match_id, steam_id)
    """,
    "analyses": f"""
        {ID},
        {CREATED_AT},
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        focus_team_id INTEGER NOT NULL REFERENCES match_teams (id),
        status TEXT NOT NULL DEFAULT 'queued'
            CHECK (status IN ('queued', 'running', 'ready', 'failed')),
        report_json TEXT,
        advanced_status TEXT NOT NULL DEFAULT 'none'
            CHECK (advanced_status IN ('none', 'queued', 'running', 'ready', 'failed')),
        advanced_json TEXT,
        failure_reason TEXT,
        ready_at TEXT,
        UNIQUE (match_id, focus_team_id)
    """,
    "jobs": f"""
        {ID},
        {CREATED_AT},
        type TEXT NOT NULL
            CHECK (type IN ('read_roster', 'analyze', 'analyze_advanced', 'summarize')),
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        analysis_id INTEGER REFERENCES analyses (id) ON DELETE CASCADE,
        status TEXT NOT NULL DEFAULT 'queued'
            CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
        priority INTEGER NOT NULL DEFAULT 0,
        step TEXT,
        attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
        heartbeat_at TEXT,
        error_detail TEXT,
        started_at TEXT,
        finished_at TEXT
    """,
    "ai_summaries": f"""
        {ID},
        {CREATED_AT},
        analysis_id INTEGER NOT NULL REFERENCES analyses (id) ON DELETE CASCADE,
        tier TEXT NOT NULL CHECK (tier IN ('basic', 'advanced')),
        language TEXT NOT NULL CHECK (language IN ('zh', 'en')),
        version INTEGER NOT NULL DEFAULT 1,
        status TEXT NOT NULL CHECK (status IN ('ready', 'failed', 'over_budget')),
        points_json TEXT,
        model TEXT NOT NULL,
        prompt_version TEXT NOT NULL,
        UNIQUE (analysis_id, tier, version)
    """,
    "diamond_ledger": f"""
        {ID},
        {CREATED_AT},
        user_id INTEGER NOT NULL REFERENCES users (id),
        delta INTEGER NOT NULL CHECK (delta <> 0),
        reason TEXT NOT NULL CHECK (reason IN (
            'invite_bonus', 'admin_grant', 'unlock_charge', 'unlock_refund',
            'question_charge', 'question_refund', 'purchase'
        )),
        balance_after INTEGER NOT NULL CHECK (balance_after >= 0),
        analysis_id INTEGER REFERENCES analyses (id) ON DELETE SET NULL,
        match_id INTEGER REFERENCES matches (id) ON DELETE SET NULL,
        refund_of_id INTEGER UNIQUE REFERENCES diamond_ledger (id),
        operator_id INTEGER REFERENCES users (id),
        note TEXT
    """,
    "analysis_unlocks": f"""
        {ID},
        {CREATED_AT},
        analysis_id INTEGER NOT NULL UNIQUE REFERENCES analyses (id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users (id),
        method TEXT NOT NULL CHECK (method IN ('diamonds', 'membership')),
        ledger_id INTEGER UNIQUE REFERENCES diamond_ledger (id),
        CHECK ((method = 'diamonds') = (ledger_id IS NOT NULL))
    """,
    "ai_calls": f"""
        {ID},
        {CREATED_AT},
        purpose TEXT NOT NULL CHECK (purpose IN ('summary', 'question', 'eval')),
        model TEXT NOT NULL,
        user_id INTEGER REFERENCES users (id) ON DELETE SET NULL,
        analysis_id INTEGER REFERENCES analyses (id) ON DELETE SET NULL,
        input_tokens INTEGER NOT NULL DEFAULT 0,
        cached_tokens INTEGER NOT NULL DEFAULT 0,
        output_tokens INTEGER NOT NULL DEFAULT 0,
        cost_micro_yuan INTEGER NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('ok', 'error')),
        latency_ms INTEGER
    """,
    "settings": f"""
        key TEXT NOT NULL PRIMARY KEY,
        {CREATED_AT},
        value TEXT NOT NULL,
        updated_by INTEGER REFERENCES users (id)
    """,
}

# 唯一索引（邮箱、public_id、解锁记录等）由表里的 UNIQUE 建立。
INDEXES = [
    "CREATE INDEX ix_matches_user_id_created_at ON matches (user_id, created_at)",
    "CREATE INDEX ix_jobs_status_priority_created_at ON jobs (status, priority DESC, created_at)",
    "CREATE INDEX ix_matches_expires_at ON matches (expires_at)",
    "CREATE INDEX ix_diamond_ledger_user_id_created_at ON diamond_ledger (user_id, created_at)",
    "CREATE INDEX ix_ai_calls_created_at ON ai_calls (created_at)",
    "CREATE INDEX ix_sessions_user_id ON sessions (user_id)",
    "CREATE INDEX ix_memberships_user_id_expires_at ON memberships (user_id, expires_at)",
]

# 只写已经确定的 3 项，其余待定项不写入。
SETTINGS = {
    "retention_days": "30",
    "failed_demo_retention_days": "7",
    "unselected_upload_ttl_hours": "24",
}


def upgrade() -> None:
    for name, columns in TABLES.items():
        op.execute(f"CREATE TABLE {name} ({columns})")
    for index in INDEXES:
        op.execute(index)
    for key, value in SETTINGS.items():
        op.execute(f"INSERT INTO settings (key, value) VALUES ('{key}', '{value}')")


def downgrade() -> None:
    # 先断开 users 对邀请码的引用，再按相反的顺序删除，引用别人的表先删。
    op.execute("UPDATE users SET invite_code_id = NULL")
    for name in reversed(TABLES):
        op.execute(f"DROP TABLE {name}")
