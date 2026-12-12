"""上传到报告：本机用户、失败原因改存代码、队名可以为空

字段以 docs/facts/database-schema.md 为准（SPEC-003 补充细节第 1 至 3 条）。

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# M2 还没有账号，本地的上传都记在“本机用户”名下。它已停用，密码也不是有效的哈希值，不能登录。
LOCAL_USER_EMAIL = "local@localhost"


def rebuild_match_teams(name_column: str) -> None:
    """SQLite 不能直接改默认值，只能新建一张表、搬数据、再换回原名。"""
    op.execute(f"""
        CREATE TABLE match_teams_new (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        team_key TEXT NOT NULL CHECK (team_key IN ('A', 'B')),
        {name_column},
        final_score INTEGER,
        UNIQUE (match_id, team_key)
        )
    """)
    columns = "id, created_at, match_id, team_key, name, final_score"
    op.execute(f"INSERT INTO match_teams_new ({columns}) SELECT {columns} FROM match_teams")
    op.execute("DROP TABLE match_teams")
    op.execute("ALTER TABLE match_teams_new RENAME TO match_teams")


def upgrade() -> None:
    op.execute("ALTER TABLE matches RENAME COLUMN failure_reason TO failure_code")
    op.execute("ALTER TABLE analyses RENAME COLUMN failure_reason TO failure_code")
    rebuild_match_teams("name TEXT NOT NULL DEFAULT ''")
    # 回退时本机用户名下还有比赛就会保留它，再次升级时不重复建。
    op.execute(
        "INSERT OR IGNORE INTO users (email, password_hash, status) "
        f"VALUES ('{LOCAL_USER_EMAIL}', '!', 'disabled')"
    )


def downgrade() -> None:
    op.execute(
        f"DELETE FROM users WHERE email = '{LOCAL_USER_EMAIL}' "
        "AND NOT EXISTS (SELECT 1 FROM matches WHERE matches.user_id = users.id)"
    )
    rebuild_match_teams("name TEXT NOT NULL")
    op.execute("ALTER TABLE analyses RENAME COLUMN failure_code TO failure_reason")
    op.execute("ALTER TABLE matches RENAME COLUMN failure_code TO failure_reason")
