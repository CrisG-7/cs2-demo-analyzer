"""数据库迁移命令：建表、约束、初始配置、回退。每次使用全新的临时数据库。"""

import re
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

TABLES = {
    "users", "invite_codes", "sessions", "memberships", "matches", "match_teams",
    "match_players", "analyses", "analysis_unlocks", "jobs", "ai_summaries",
    "diamond_ledger", "ai_calls", "settings",
}  # fmt: skip
LATER = "2026-12-31T00:00:00.000Z"
NOW = "2026-12-03T10:00:00.123Z"


def business_tables(db) -> set[str]:
    rows = db.run("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
    return {name for (name,) in rows} - {"alembic_version"}


@pytest.fixture
def data(db):
    """一名管理员、一名用户和一场分析过的比赛，覆盖各表之间的引用。"""
    admin = db.insert("users", email="admin@example.com", password_hash="x", role="admin")
    code = db.insert("invite_codes", code="C1", created_by=admin)
    user = db.insert("users", email="a@example.com", password_hash="x", invite_code_id=code)
    db.insert("sessions", token_hash="t1", user_id=user, expires_at=LATER)
    db.insert("memberships", user_id=user, source="admin_grant", starts_at=NOW, expires_at=LATER)
    match = db.insert(
        "matches", public_id="m1", user_id=user, original_filename="a.dem", file_size=1, expires_at=LATER
    )
    team = db.insert("match_teams", match_id=match, team_key="A", name="A")
    db.insert("match_players", match_id=match, team_id=team, steam_id="1", name="p")
    analysis = db.insert("analyses", match_id=match, focus_team_id=team)
    db.insert("jobs", type="analyze", match_id=match, analysis_id=analysis)
    db.insert(
        "ai_summaries", analysis_id=analysis, tier="basic", language="zh", status="ready",
        model="deepseek-flash", prompt_version="1",
    )  # fmt: skip
    charge = db.insert(
        "diamond_ledger", user_id=user, delta=-1, reason="unlock_charge", balance_after=0,
        analysis_id=analysis, match_id=match,
    )  # fmt: skip
    db.insert(
        "analysis_unlocks", analysis_id=analysis, user_id=user, method="diamonds", ledger_id=charge
    )
    db.insert(
        "ai_calls", purpose="summary", model="deepseek-flash", user_id=user, analysis_id=analysis,
        cost_micro_yuan=1, status="ok",
    )  # fmt: skip
    return SimpleNamespace(
        admin=admin, code=code, user=user, match=match, team=team, analysis=analysis, charge=charge
    )


def test_upgrade_creates_all_tables(db):
    assert business_tables(db) == TABLES


def test_settings_has_only_the_decided_values(db):
    assert dict(db.run("SELECT key, value FROM settings")) == {
        "retention_days": "30",
        "failed_demo_retention_days": "7",
        "unselected_upload_ttl_hours": "24",
    }


def test_wal_and_foreign_keys_on_every_connection(db):
    assert db.run("PRAGMA journal_mode") == [("wal",)]
    assert db.run("PRAGMA foreign_keys") == [(1,)]


def test_created_at_is_utc_milliseconds(db, data):
    [(created_at,)] = db.run("SELECT created_at FROM users WHERE id = :id", id=data.user)
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", created_at)


def test_upgrading_again_keeps_data(db, data):
    db.upgrade()
    assert db.run("SELECT count(*) FROM users") == [(3,)]  # 包括本机用户


def test_downgrade_with_data_then_upgrade_again(db, data):
    db.downgrade()
    assert business_tables(db) == set()
    db.upgrade()
    assert business_tables(db) == TABLES
    assert db.run("SELECT email FROM users") == [("local@localhost",)]


def structure(db) -> dict:
    """每张表的列、外键和索引，不管建表语句怎么写。"""
    return {
        table: [sorted(db.run(f"PRAGMA {what}({table})")) for what in ("table_info", "foreign_key_list", "index_list")]
        for table in business_tables(db)
    }


def test_downgrade_to_0_2_0_restores_structure_and_keeps_data(db_path):
    from conftest import Database

    db = Database(db_path)
    db.upgrade("0001")
    before = structure(db)
    user = db.insert("users", email="a@example.com", password_hash="x")
    match = db.insert(
        "matches", public_id="m1", user_id=user, original_filename="a.dem", file_size=1, expires_at=LATER,
        failure_reason="why",
    )  # fmt: skip
    team = db.insert("match_teams", match_id=match, team_key="A", name="AR", final_score=13)
    db.insert("match_players", match_id=match, team_id=team, steam_id="1", name="p")
    db.insert("analyses", match_id=match, focus_team_id=team)

    db.upgrade()
    assert structure(db) != before
    assert db.run("SELECT failure_code FROM matches") == [("why",)]
    local = db.run("SELECT id FROM users WHERE email = 'local@localhost'")[0][0]
    db.insert(
        "matches", public_id="m2", user_id=local, original_filename="b.dem", file_size=1, expires_at=LATER
    )

    db.downgrade("0001")
    assert structure(db) == before
    assert db.run("SELECT name, final_score FROM match_teams") == [("AR", 13)]
    for table in ("match_players", "analyses"):
        assert db.run(f"SELECT count(*) FROM {table}") == [(1,)]
    assert db.run("SELECT count(*) FROM matches") == [(2,)]  # 本机用户名下还有比赛，所以也保留
    db.upgrade()
    assert db.run("SELECT count(*) FROM users") == [(2,)]


def test_local_user_is_removed_on_downgrade_when_unused(db):
    db.downgrade("0001")
    assert db.run("SELECT count(*) FROM users") == [(0,)]


def test_local_user_cannot_log_in(db):
    assert db.run("SELECT status, password_hash, role FROM users") == [("disabled", "!", "player")]


def test_team_name_can_be_empty(db, data):
    db.insert("match_teams", match_id=data.match, team_key="B")
    assert db.run("SELECT name FROM match_teams WHERE team_key = 'B'") == [("",)]


def test_failed_migration_leaves_nothing_behind(db_path):
    from conftest import Database

    database = Database(db_path)
    db_path.touch()
    database.run("CREATE TABLE settings (x)")  # 让建表中途失败
    with pytest.raises(Exception, match="already exists"):
        database.upgrade()
    assert business_tables(database) == {"settings"}


def test_unknown_foreign_key_is_rejected(db):
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        db.insert("sessions", token_hash="t", user_id=999, expires_at=LATER)


def test_duplicate_email_is_rejected(db, data):
    with pytest.raises(IntegrityError, match="UNIQUE"):
        db.insert("users", email="a@example.com", password_hash="x")


# 每一行：把这张表里已有的一行改成不允许的值，应当被拒绝。
@pytest.mark.parametrize(
    "change",
    [
        "users SET email = 'A@example.com'",
        "users SET role = 'x'",
        "users SET status = 'x'",
        "users SET locale = 'fr'",
        "users SET diamond_balance = -1",
        "invite_codes SET bonus_diamonds = -1",
        "invite_codes SET max_uses = 0",
        "invite_codes SET used_count = 2",
        "invite_codes SET status = 'x'",
        "memberships SET source = 'x'",
        "memberships SET expires_at = starts_at",
        "matches SET status = 'x'",
        "match_teams SET team_key = 'C'",
        "analyses SET status = 'x'",
        "analyses SET advanced_status = 'x'",
        "jobs SET type = 'x'",
        "jobs SET status = 'x'",
        "jobs SET attempts = -1",
        "ai_summaries SET tier = 'x'",
        "ai_summaries SET language = 'fr'",
        "ai_summaries SET status = 'x'",
        "diamond_ledger SET delta = 0",
        "diamond_ledger SET reason = 'x'",
        "diamond_ledger SET balance_after = -1",
        "analysis_unlocks SET method = 'x'",
        "analysis_unlocks SET ledger_id = NULL",
        "analysis_unlocks SET method = 'membership'",
        "ai_calls SET purpose = 'x'",
        "ai_calls SET status = 'x'",
    ],
)
def test_disallowed_values_are_rejected(db, data, change):
    with pytest.raises(IntegrityError, match="CHECK"):
        db.run(f"UPDATE {change}")


def test_values_left_to_the_application_are_allowed(db, data):
    db.run("UPDATE ai_summaries SET model = 'another-model'")
    db.run("UPDATE memberships SET plan = 'yearly'")
    db.run("UPDATE jobs SET attempts = 4")


def test_several_membership_unlocks_without_ledger(db, data):
    for key in ("B", "A"):
        match = db.insert(
            "matches", public_id=f"m-{key}", user_id=data.user, original_filename="b.dem",
            file_size=1, expires_at=LATER,
        )  # fmt: skip
        team = db.insert("match_teams", match_id=match, team_key=key, name=key)
        analysis = db.insert("analyses", match_id=match, focus_team_id=team)
        db.insert("analysis_unlocks", analysis_id=analysis, user_id=data.user, method="membership")


def test_refund_only_once(db, data):
    refund = {
        "user_id": data.user, "delta": 1, "reason": "unlock_refund", "balance_after": 1,
        "refund_of_id": data.charge,
    }  # fmt: skip
    db.insert("diamond_ledger", **refund)
    with pytest.raises(IntegrityError, match="UNIQUE"):
        db.insert("diamond_ledger", **refund)


def test_deleting_analysis_keeps_ledger_linked_to_match(db, data):
    db.run("DELETE FROM analyses WHERE id = :id", id=data.analysis)
    assert db.run("SELECT analysis_id, match_id FROM diamond_ledger") == [(None, data.match)]
    assert db.run("SELECT user_id, analysis_id FROM ai_calls") == [(data.user, None)]
    for table in ("analysis_unlocks", "ai_summaries", "jobs"):
        assert db.run(f"SELECT count(*) FROM {table}") == [(0,)]


def test_deleting_match_removes_everything_about_it(db, data):
    db.run("DELETE FROM matches WHERE id = :id", id=data.match)
    for table in ("match_teams", "match_players", "analyses", "jobs", "ai_summaries"):
        assert db.run(f"SELECT count(*) FROM {table}") == [(0,)]
    assert db.run("SELECT analysis_id, match_id FROM diamond_ledger") == [(None, None)]


def test_user_with_records_cannot_be_deleted(db, data):
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        db.run("DELETE FROM users WHERE id = :id", id=data.user)


def test_deleting_user_without_records_clears_sessions_and_keeps_costs(db):
    user = db.insert("users", email="b@example.com", password_hash="x")
    db.insert("sessions", token_hash="t", user_id=user, expires_at=LATER)
    db.insert(
        "ai_calls", purpose="eval", model="m", user_id=user, cost_micro_yuan=1, status="ok"
    )
    db.run("DELETE FROM users WHERE id = :id", id=user)
    assert db.run("SELECT count(*) FROM sessions") == [(0,)]
    assert db.run("SELECT user_id FROM ai_calls") == [(None,)]
