"""从上传到报告：用接口走完整条流程，让解析进程处理完任务再查结果。

读 demo 的子进程换成假的（名单和比赛明细是手写的）；真实 demo 的流程在 test_flow_real_demo.py。
"""

import json
import threading

import polars as pl
import pytest
from match_factory import A_PLAYERS, B_PLAYERS, RoundSpec, make_match

from analysis.demo_parser import DEMO_MAGIC
from db.engine import utc_text
from worker import jobs, tasks
from worker.loop import run_once

DEMO = DEMO_MAGIC + b"x" * 100
# A 赢手枪局后 2 : 1
SPECS = [RoundSpec(winner="A"), RoundSpec(winner="A"), RoundSpec(winner="B", a_value=2_000)]


class FakeDemo:
    """代替读 demo 的子进程，记下被调用了几次，也可以指定出错。"""

    def __init__(self):
        self.calls = []
        self.names = {"A": "Alpha", "B": "TEAM B"}
        self.errors = []  # 依次抛出，用完后正常返回

    def __call__(self, job, stop, mode, *args):
        self.calls.append(mode)
        assert args[0].read_bytes() == DEMO
        if self.errors:
            raise self.errors.pop(0)
        if mode == "parse":
            make_match(args[1], SPECS)
            return {"ok": True}
        teams = {
            key: {"name": self.names[key], "players": [{"steam_id": s, "name": n} for s, n in players]}
            for key, players in (("A", A_PLAYERS), ("B", B_PLAYERS))
        }
        return {"ok": True, "roster": {"map": "de_mirage", "teams": teams}}


@pytest.fixture
def demo(monkeypatch) -> FakeDemo:
    fake = FakeDemo()
    monkeypatch.setattr(tasks, "read_demo", fake)
    return fake


@pytest.fixture
def match_id(client) -> str:
    return client.post("/api/matches", content=DEMO, headers={"X-Filename": "a.dem"}).json()["id"]


def work() -> None:
    while run_once():
        pass


def start(client, match_id, team):
    return client.post(f"/api/matches/{match_id}/analyses", json={"team": team})


def progress(client, match_id, team="A"):
    body = client.get(f"/api/matches/{match_id}/analyses/{team}").json()
    return body["status"], body["failure"], [s["status"] for s in body["steps"]]


def raw_file(db, match_id):
    return db.path.parent / "uploads" / f"{match_id}.dem"


def crash(code="analysis_failed"):
    return tasks.TaskError(code, "解析进程异常退出（退出码 -9）", retry=True)


def damaged():
    return tasks.TaskError("demo_damaged", "文件损坏或不完整", retry=False)


# ---------------------------------------------------------------------------
# 名单
# ---------------------------------------------------------------------------


def test_roster(client, demo, match_id):
    before = client.get(f"/api/matches/{match_id}").json()
    assert (before["status"], before["teams"], before["filename"]) == ("reading", {}, "a.dem")
    work()
    after = client.get(f"/api/matches/{match_id}").json()
    assert (after["status"], after["map"]) == ("ready", "de_mirage")
    assert after["teams"]["A"] == {"name": "Alpha", "players": ["A1", "A2", "A3", "A4", "A5"]}
    assert after["teams"]["B"] == {"name": None, "players": ["B1", "B2", "B3", "B4", "B5"]}


@pytest.mark.parametrize(
    "stored, shown",
    [("", None), (None, None), ("TEAM A", None), (" team b ", None), ("Team A1", "Team A1"), ("AR", "AR")],
)
def test_default_team_names_are_not_real_names(db, client, demo, match_id, stored, shown):
    demo.names["A"] = stored
    work()
    assert client.get(f"/api/matches/{match_id}").json()["teams"]["A"]["name"] == shown
    # 数据库里存原样
    assert db.run("SELECT name FROM match_teams WHERE team_key = 'A'") == [(stored or "",)]


def test_analysis_needs_the_roster_first(client, demo, match_id):
    response = start(client, match_id, "A")
    assert (response.status_code, response.json()) == (409, {"error": {"code": "not_ready"}})


def test_roster_failure(db, client, demo, match_id):
    demo.errors = [damaged()]
    work()
    body = client.get(f"/api/matches/{match_id}").json()
    assert (body["status"], body["failure"]) == ("failed", "demo_damaged")
    assert [s["status"] for s in body["steps"]] == ["done", "failed", "waiting", "waiting", "waiting"]
    assert raw_file(db, match_id).exists()


# ---------------------------------------------------------------------------
# 分析和进度
# ---------------------------------------------------------------------------


def test_progress_follows_the_job(db, client, demo, match_id, monkeypatch):
    work()
    assert start(client, match_id, "A").status_code == 201
    assert progress(client, match_id) == ("running", None, ["done", "done", "waiting", "waiting", "waiting"])

    seen = []

    def watch(name):
        original = getattr(tasks, name)

        def wrapped(*args):
            seen.append(progress(client, match_id))
            return original(*args)

        monkeypatch.setattr(tasks, name, wrapped)

    for name in ("read_demo", "build_overview", "_delete_raw_demo"):
        watch(name)
    work()
    assert seen == [
        ("running", None, ["done", "done", "running", "waiting", "waiting"]),
        ("running", None, ["done", "done", "done", "running", "waiting"]),
        ("running", None, ["done", "done", "done", "done", "running"]),
    ]
    assert progress(client, match_id) == ("ready", None, ["done"] * 5)


def test_elapsed_time_is_only_shown_while_parsing(db, client, demo, match_id):
    work()
    start(client, match_id, "A")
    db.run("UPDATE jobs SET status = 'running', step = 'parse', started_at = :t WHERE type = 'analyze'", t=utc_text(-12.5))
    steps = client.get(f"/api/matches/{match_id}/analyses/A").json()["steps"]
    assert [s["elapsed_seconds"] for s in steps] == [None, None, 12, None, None]


def test_success_deletes_the_demo(db, client, demo, match_id):
    work()
    start(client, match_id, "A")
    assert raw_file(db, match_id).exists()
    work()
    assert not raw_file(db, match_id).exists()
    assert db.run("SELECT status, raw_path, parquet_dir FROM matches") == [("parsed", None, f"matches/{match_id}")]
    assert db.run("SELECT team_key, final_score FROM match_teams") == [("A", 2), ("B", 1)]


def test_report(client, demo, match_id):
    work()
    start(client, match_id, "A")
    assert client.get(f"/api/matches/{match_id}/analyses/A/report").json() == {"error": {"code": "not_ready"}}
    work()
    body = client.get(f"/api/matches/{match_id}/analyses/A/report").json()
    assert (body["map"], body["focus"]) == ("de_mirage", "A")
    assert body["teams"] == {"A": {"name": "Alpha", "score": 2}, "B": {"name": None, "score": 1}}
    assert [(r["round"], r["winner"], r["teams"]["A"]["buy"]) for r in body["rounds"]] == [
        (1, "A", "pistol"), (2, "A", "full"), (3, "B", "eco"),
    ]  # fmt: skip
    assert body["pistols"] == [{"round": 1, "winner": "A"}]
    assert [(b["buy"], b["rounds"]) for b in body["buys"]] == [
        ("full", [2]), ("half", []), ("force", []), ("eco", [3]), ("pistol", [1]),
    ]  # fmt: skip
    assert body["key_rounds"] == [{"round": 3, "reasons": []}]


def test_report_from_an_older_version_is_calculated_again(db, client, demo, match_id):
    work()
    start(client, match_id, "A")
    work()
    url = f"/api/matches/{match_id}/analyses/A/report"
    expected = client.get(url).json()
    old = json.dumps({"halves": [], "pistols": [], "buys": [{"buy": "full", "rounds": 1}], "situations": []})
    db.run("UPDATE analyses SET report_json = :old, advanced_json = NULL", old=old)
    assert client.get(url).json() == expected
    assert client.get(url).json() == expected
    # 202aaf3 已有两份缓存，不能沿用其中仅按轨迹统计的次数和全局分母。
    stale = json.dumps({"version": 4, "players": [{"recorded": 3}]})
    db.run("UPDATE analyses SET report_json=:stale, advanced_json='{}'", stale=stale)
    assert client.get(url).json() == expected
    assert client.get(url).json() == expected
    base, advanced = db.run("SELECT report_json, advanced_json FROM analyses")[0]
    assert json.loads(base)["players"] == expected["players"]
    assert json.loads(advanced) == expected["advanced"]
    assert expected["advanced"]["legacy"]
    assert all(p["sniper"] is None for p in expected["players"])
    assert demo.calls == ["roster", "parse"]


def test_round_detail(client, demo, match_id):
    assert client.get(f"/api/matches/{match_id}/rounds/1").status_code == 404  # 还没解析
    work()
    start(client, match_id, "A")
    work()
    body = client.get(f"/api/matches/{match_id}/rounds/3").json()
    assert (body["winner"], body["teams"]["A"]["equipment_total"], body["teams"]["A"]["equipment"]) == ("B", 2000, 400)
    assert client.get(f"/api/matches/{match_id}/rounds/4").json() == {"error": {"code": "not_found"}}


def test_switching_sides_does_not_parse_again(db, client, demo, match_id):
    work()
    start(client, match_id, "A")
    work()
    assert start(client, match_id, "B").status_code == 201
    assert progress(client, match_id, "B") == ("running", None, ["done", "done", "done", "waiting", "waiting"])
    work()
    assert demo.calls == ["roster", "parse"]
    assert client.get(f"/api/matches/{match_id}/analyses/B/report").json()["focus"] == "B"
    # 再换回来：直接用已有的，不重复建
    response = start(client, match_id, "A")
    assert (response.status_code, response.json()) == (200, {"status": "ready"})
    assert db.run("SELECT count(*) FROM analyses") == [(2,)]
    assert db.run("SELECT count(*) FROM jobs WHERE type = 'analyze'") == [(2,)]


@pytest.mark.parametrize(
    "path", ["", "/analyses/A", "/analyses/A/report", "/rounds/1", "/analyses/C"]
)
def test_unknown_match(client, path):
    response = client.get(f"/api/matches/nope{path}")
    assert response.status_code in (404, 422)
    assert set(response.json()["error"]) == {"code"}


def test_unknown_team_is_rejected(client, demo, match_id):
    work()
    assert start(client, match_id, "C").json() == {"error": {"code": "invalid_request"}}
    assert client.get(f"/api/matches/{match_id}/analyses/B").json() == {"error": {"code": "not_found"}}


# ---------------------------------------------------------------------------
# 失败、重试和中断
# ---------------------------------------------------------------------------


def test_damaged_demo_fails_while_parsing(db, client, demo, match_id):
    work()
    start(client, match_id, "A")
    demo.errors = [damaged()]
    work()
    assert progress(client, match_id) == (
        "failed", "demo_damaged", ["done", "done", "failed", "waiting", "waiting"],
    )  # fmt: skip
    assert demo.calls == ["roster", "parse"]  # 再试也不会变好，不重试
    assert raw_file(db, match_id).exists()
    assert db.run("SELECT status, failure_code FROM matches") == [("failed", "demo_damaged")]
    assert db.run("SELECT error_detail FROM jobs WHERE type = 'analyze'") == [("文件损坏或不完整",)]


def test_crash_is_retried(db, client, demo, match_id):
    work()
    start(client, match_id, "A")
    demo.errors = [crash(), crash()]
    work()
    assert progress(client, match_id)[0] == "ready"
    assert db.run("SELECT attempts, status FROM jobs WHERE type = 'analyze'") == [(3, "succeeded")]


def test_three_crashes_fail(db, client, demo, match_id):
    work()
    start(client, match_id, "A")
    demo.errors = [crash(), crash(), crash()]
    work()
    assert progress(client, match_id)[:2] == ("failed", "analysis_failed")
    assert db.run("SELECT attempts, status FROM jobs WHERE type = 'analyze'") == [(3, "failed")]
    assert raw_file(db, match_id).exists()


def test_failed_analysis_can_be_started_again(client, demo, match_id):
    work()
    start(client, match_id, "A")
    demo.errors = [damaged()]
    work()
    assert start(client, match_id, "A").status_code == 201
    assert progress(client, match_id)[0] == "running"
    work()
    assert progress(client, match_id) == ("ready", None, ["done"] * 5)


def test_failure_after_parsing_keeps_the_details(db, client, demo, match_id, monkeypatch):
    work()
    start(client, match_id, "A")
    with monkeypatch.context() as patch:
        patch.setattr(tasks, "build_report", lambda *_: 1 / 0)
        work()
    assert progress(client, match_id) == (
        "failed", "analysis_failed", ["done", "done", "done", "failed", "waiting"],
    )  # fmt: skip
    assert db.run("SELECT status, failure_code FROM matches") == [("parsed", None)]
    assert demo.calls == ["roster", "parse"]  # 重试了 3 次，但没有重新解析


def killed_while_running(db, seconds_ago=60):
    """解析进程被强行结束：任务停在进行中，心跳不再更新。"""
    job = jobs.claim()
    db.run("UPDATE jobs SET heartbeat_at = :t WHERE id = :id", t=utc_text(-seconds_ago), id=job.id)
    return job


def test_job_continues_after_the_worker_was_killed(db, client, demo, match_id):
    work()
    start(client, match_id, "A")
    killed_while_running(db)
    work()
    assert progress(client, match_id)[0] == "ready"
    assert db.run("SELECT attempts FROM jobs WHERE type = 'analyze'") == [(2,)]


def test_worker_killed_three_times_fails(db, client, demo, match_id):
    work()
    start(client, match_id, "A")
    for _ in range(3):
        killed_while_running(db)
        jobs.recover_stale()
    work()
    assert progress(client, match_id)[:2] == ("failed", "analysis_failed")


def test_running_job_with_a_fresh_heartbeat_is_left_alone(db, client, demo, match_id):
    killed_while_running(db, seconds_ago=10)
    assert run_once() is False


def test_result_of_a_lost_job_is_dropped(db, client, demo, match_id):
    old = killed_while_running(db)
    jobs.recover_stale()
    new = jobs.claim()
    assert (new.id, new.attempts) == (old.id, 2)
    with pytest.raises(jobs.JobLost):
        tasks.run(old, threading.Event())
    assert db.run("SELECT count(*) FROM match_teams") == [(0,)]


def test_stopping_the_worker_puts_the_job_back(db, client, demo, match_id):
    demo.errors = [tasks.Stopped()]
    run_once()
    assert db.run("SELECT status, attempts, step FROM jobs") == [("queued", 0, None)]
    assert client.get(f"/api/matches/{match_id}").json()["status"] == "reading"


def test_members_first_then_oldest(db, client, demo):
    ids = [client.post("/api/matches", content=DEMO, headers={"X-Filename": "a.dem"}).json()["id"] for _ in range(3)]
    db.run("UPDATE jobs SET priority = 1 WHERE id = 3")
    assert [jobs.claim().match_id for _ in ids] == [3, 1, 2]
    assert jobs.claim() is None


# ---------------------------------------------------------------------------
# 最近的分析
# ---------------------------------------------------------------------------


def recent(client):
    return [(i["id"], i["focus"], i["status"], i["failure"]) for i in client.get("/api/matches").json()["items"]]


def upload(client):
    return client.post("/api/matches", content=DEMO, headers={"X-Filename": "a.dem"}).json()["id"]


def test_recent_is_empty_at_first(client):
    assert client.get("/api/matches").json() == {"items": []}


def test_recent_statuses(db, client, demo):
    first = upload(client)
    assert recent(client) == [(first, None, "awaiting_team", None)]  # 还在读名单
    work()
    assert recent(client) == [(first, None, "awaiting_team", None)]
    start(client, first, "A")
    assert recent(client) == [(first, "A", "analyzing", None)]
    work()
    start(client, first, "B")
    assert recent(client) == [(first, "B", "analyzing", None), (first, "A", "ready", None)]

    second = upload(client)
    demo.errors = [tasks.TaskError("roster_failed", "x", retry=False)]
    work()
    assert recent(client)[0] == (second, None, "failed", "roster_failed")
    third = upload(client)
    work()
    start(client, third, "A")
    demo.errors = [damaged()]
    work()
    assert recent(client)[0] == (third, "A", "failed", "demo_damaged")


def test_recent_shows_at_most_50_newest_first(client, demo):
    ids = [upload(client) for _ in range(52)]
    assert [i[0] for i in recent(client)] == ids[::-1][:50]


def test_version_five_retry_and_side_switch_without_original_demo(db, client, demo, match_id):
    work()
    start(client, match_id, "A")
    work()
    url = f"/api/matches/{match_id}/analyses"
    expected = client.get(f"{url}/A/report").json()
    stale = json.dumps({"version": 5, "players": [{"role": "opener"}]})
    db.run("UPDATE analyses SET report_json=:stale, advanced_json='{}'", stale=stale)
    path = db.path.parent / "matches" / match_id / "meta.json"
    metadata = path.read_bytes()
    path.unlink()
    limited = client.get(f"{url}/A/report").json()
    assert limited["advanced"]["unavailable"] and limited["players"] == []
    assert all(limited[key] == expected[key] for key in ("rounds", "halves", "buys", "key_rounds"))
    assert client.get(f"/api/matches/{match_id}/rounds/1").status_code == 503
    start(client, match_id, "B")
    work()
    other = client.get(f"{url}/B/report").json()
    assert other["focus"] == "B" and other["advanced"]["unavailable"]
    assert other["rounds"] == expected["rounds"] and other["buys"]
    path.write_bytes(metadata)
    assert client.get(f"{url}/A/report").json() == expected
    recovered = client.get(f"{url}/B/report").json()
    assert all("sniper_kills" in p and p["a"] is None for p in recovered["players"])
    assert recovered["advanced"]["evidence"] == expected["advanced"]["evidence"]
    assert demo.calls == ["roster", "parse"]


def test_detail_recovery_refreshes_both_cached_teams_and_rounds(db, client, demo, match_id):
    work()
    for team in "AB":
        start(client, match_id, team)
        work()

    url = f"/api/matches/{match_id}"
    directory = db.path.parent / "matches" / match_id

    def reports():
        def read(side):
            return client.get(f"{url}/analyses/{side}/report").json()

        a, b = read("A"), read("B")
        assert a == read("A")
        assert a["advanced"]["evidence"] == b["advanced"]["evidence"]
        assert "_details" not in a and "_details" not in b
        return a, b

    original = reports()
    assert original[0]["players"][0]["k"] == 3
    assert original[1]["players"][0]["recorded"]["smoke"] == 3
    path = directory / "kills.parquet"
    saved = path.read_bytes()
    path.unlink()
    a, b = reports()
    assert a["players"][0]["k"] is None
    assert b["players"][0]["recorded"]["smoke"] == 0
    assert not client.get(f"{url}/rounds/1").json()["kills_recorded"]
    path.write_bytes(saved)
    assert reports() == original
    assert client.get(f"{url}/rounds/1").json()["kills_recorded"]

    path = directory / "positions.parquet"
    saved = path.read_bytes()
    path.unlink()
    assert reports()[0]["advanced"]["evidence"]["1"]["setup"]["CT"]["sampled"] is None
    # 原位更换明细内容，即使路径及存在状态不变，也要撤销旧推断。
    path.write_bytes(saved)
    assert reports() == original
    pl.read_parquet(path).with_columns(tick=pl.col("tick") + 1280).write_parquet(path)
    assert reports()[0]["advanced"]["evidence"]["1"]["setup"]["CT"]["sampled"] == 20
    path.write_bytes(saved)
    assert reports() == original
    assert demo.calls == ["roster", "parse"]


def test_version_six_cache_without_file_state_is_rebuilt_once(db, client, demo, match_id, monkeypatch):
    work()
    start(client, match_id, "A")
    work()
    url = f"/api/matches/{match_id}/analyses/A/report"
    expected = client.get(url).json()
    stale = json.dumps({"version": 6, "players": [{"k": None}]})
    db.run("UPDATE analyses SET report_json=:stale, advanced_json='{}'", stale=stale)
    assert client.get(url).json() == expected
    monkeypatch.setattr("app.matches.restore_advanced", lambda *_: pytest.fail("未变更的明细不应再次补算"))
    assert client.get(url).json() == expected
