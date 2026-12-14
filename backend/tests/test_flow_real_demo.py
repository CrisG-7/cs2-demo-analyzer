"""用真实 demo 走完整条流程：上传 → 名单 → 分析 → 报告，再和 0.2.0 的核对表数据逐回合比对。

用环境变量 CS2_DEMO_DIR 指定 demo 文件夹，没有指定时整个文件跳过。demo 只读，上传的是副本。
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from analysis.checklist import load_match, round_table
from worker.loop import run_once

DEMO_DIR = os.environ.get("CS2_DEMO_DIR")
pytestmark = pytest.mark.skipif(not DEMO_DIR, reason="没有设置 CS2_DEMO_DIR，跳过需要真实 demo 的测试")

BACKEND = Path(__file__).resolve().parents[1]
DEMOS = sorted(Path(DEMO_DIR).glob("*.dem"), key=lambda p: p.stat().st_size) if DEMO_DIR else []


def upload(client, demo: Path) -> str:
    with demo.open("rb") as file:
        response = client.post("/api/matches", content=file, headers={"X-Filename": demo.name})
    assert response.status_code == 201
    return response.json()["id"]


def stored_demo(db, match_id: str) -> Path:
    return db.path.parent / "uploads" / f"{match_id}.dem"


@pytest.mark.parametrize("demo", DEMOS, ids=lambda p: p.stem)
def test_upload_to_report(db, client, demo):
    match_id = upload(client, demo)
    started = time.monotonic()
    run_once()
    assert time.monotonic() - started < 10
    roster = client.get(f"/api/matches/{match_id}").json()
    assert roster["status"] == "ready"

    assert client.post(f"/api/matches/{match_id}/analyses", json={"team": "A"}).status_code == 201
    run_once()
    client.post(f"/api/matches/{match_id}/analyses", json={"team": "B"})
    run_once()
    reports = {team: client.get(f"/api/matches/{match_id}/analyses/{team}/report").json() for team in "AB"}
    assert not stored_demo(db, match_id).exists()

    # 名单和比赛明细一致
    match = load_match(db.path.parent / "matches" / match_id)
    for team in ("A", "B"):
        assert sorted(roster["teams"][team]["players"]) == sorted(p["name"] for p in match.players(team))

    # 概览和 0.2.0 核对表用的同一张表逐回合一致
    table = round_table(match)
    a = reports["A"]
    assert [a["teams"][t]["score"] for t in "AB"] == [t["final_score"] for t in match.meta["teams"]]
    assert len(a["rounds"]) == table.height
    for shown, expected in zip(a["rounds"], table.iter_rows(named=True), strict=True):
        assert (shown["round"], shown["winner"], shown["win_reason"]) == (
            expected["round_num"], expected["winner"], expected["win_reason"],
        )  # fmt: skip
        assert shown["teams"]["A"] == {
            "side": expected["a_side"], "buy": expected["a_buy"], "equipment": round(expected["a_equipment_pp"]),
        }  # fmt: skip
        assert (shown["teams"]["B"]["buy"], shown["teams"]["B"]["equipment"]) == (
            expected["b_buy"], round(expected["b_equipment_pp"]),
        )  # fmt: skip

    # 两个视角互相对得上
    for team, other in (("A", "B"), ("B", "A")):
        report = reports[team]
        assert sorted(rn for b in report["buys"] for rn in b["rounds"]) == [r["round"] for r in report["rounds"]]
        assert sum(b["wins"] for b in report["buys"]) == report["teams"][team]["score"]
        assert sum(b["losses"] for b in report["buys"]) == report["teams"][other]["score"]
        assert sum(h["wins"] for h in report["halves"]) == report["teams"][team]["score"]

    # 两队共用原始回合。每个引用必须能从对应明细核对，换队不重读原文件。
    assert a["advanced"]["evidence"] == reports["B"]["advanced"]["evidence"]
    for key, report in reports.items():
        data = report["advanced"]
        assert not data["legacy"]
        assert [p["id"] for p in report["players"]] == [p["steam_id"] for p in match.players(key)]
        assert {p["id"] for p in report["players"]} == set(data["habits"])
        assert client.get(f"/api/matches/{match_id}/analyses/{key}/report").json() == report
    for row in table.iter_rows(named=True):
        evidence = a["advanced"]["evidence"][str(row["round_num"])]
        assert evidence["entry"]["seconds"] == row["t_entry_seconds"]
        assert evidence["entry"]["pace"] == row["t_tempo"]
        for snap in evidence["setup"].values():
            ids = [p["id"] for group in ("alive", "dead") for p in snap[group]]
            assert len(ids) == len(set(ids))
    if demo.stem == "12.5_mirage":
        rounds = a["advanced"]["evidence"]
        assert [r["round"] for r in a["rounds"] if r["teams"]["B"]["side"] == "T"
                and r["teams"]["A"]["buy"] in ("force", "half")] == [3]
        assert rounds["3"]["entry"]["seconds"] == 34.75
        assert rounds["9"]["entry"]["seconds"] == 19
        assert rounds["13"]["entry"]["seconds"] == 30.375
    if demo.stem == "11.28_cache":
        assert [r["teams"]["A"]["side"] for r in a["rounds"][24:30]] == ["T"] * 3 + ["CT"] * 3

    # 每个回合都能打开详情
    for shown in a["rounds"]:
        detail = client.get(f"/api/matches/{match_id}/rounds/{shown['round']}").json()
        assert (detail["winner"], detail["win_reason"]) == (shown["winner"], shown["win_reason"])
        assert detail["teams"]["A"]["equipment"] == shown["teams"]["A"]["equipment"]
        assert all(k["victim"] for k in detail["kills"])
        assert [k["seconds"] for k in detail["kills"]] == sorted(k["seconds"] for k in detail["kills"])


@pytest.mark.parametrize("keep", [0.02, 0.5, 0.95])
def test_truncated_demo_fails_while_reading_the_roster(db, client, tmp_path, keep):
    cut = tmp_path / "cut.dem"
    data = DEMOS[0].read_bytes()
    cut.write_bytes(data[: int(len(data) * keep)])
    match_id = upload(client, cut)
    run_once()
    body = client.get(f"/api/matches/{match_id}").json()
    assert (body["status"], body["failure"]) == ("failed", "demo_damaged")


def test_demo_damaged_after_the_roster_fails_while_parsing(db, client):
    match_id = upload(client, DEMOS[0])
    run_once()
    stored = stored_demo(db, match_id)
    os.truncate(stored, stored.stat().st_size // 2)
    client.post(f"/api/matches/{match_id}/analyses", json={"team": "A"})
    run_once()
    body = client.get(f"/api/matches/{match_id}/analyses/A").json()
    assert (body["status"], body["failure"]) == ("failed", "demo_damaged")
    assert [s["status"] for s in body["steps"]] == ["done", "done", "failed", "waiting", "waiting"]
    assert stored.exists()


def wait_until(condition, seconds=60):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "等太久了"
        time.sleep(0.05)


def start_worker():
    return subprocess.Popen([sys.executable, "-m", "worker"], cwd=BACKEND, env=os.environ.copy())


def test_worker_process_stopped_and_killed_halfway(db, client):
    """解析到一半时：正常停止会把任务放回队列；强行结束后，心跳超时再重新排队。"""
    match_id = upload(client, DEMOS[-1])
    run_once()
    client.post(f"/api/matches/{match_id}/analyses", json={"team": "A"})

    def job():
        return db.run("SELECT status, step, attempts FROM jobs WHERE type = 'analyze'")[0]

    worker = start_worker()
    wait_until(lambda: job()[:2] == ("running", "parse"))
    worker.send_signal(signal.SIGTERM)
    assert worker.wait(10) == 0
    assert job() == ("queued", None, 0)

    worker = start_worker()
    wait_until(lambda: job()[:2] == ("running", "parse"))
    worker.kill()
    worker.wait(10)
    assert job() == ("running", "parse", 1)
    db.run("UPDATE jobs SET heartbeat_at = '2026-01-01T00:00:00.000Z' WHERE status = 'running'")  # 不用真等 30 秒

    worker = start_worker()
    wait_until(lambda: job()[0] == "succeeded")
    worker.send_signal(signal.SIGINT)
    assert worker.wait(10) == 0
    assert client.get(f"/api/matches/{match_id}/analyses/A").json()["status"] == "ready"


def test_key_economy_rounds_of_mirage(db, client):
    """SPEC-003 验收条件 E3。"""
    match_id = upload(client, Path(DEMO_DIR) / "12.5_mirage.dem")
    run_once()
    client.post(f"/api/matches/{match_id}/analyses", json={"team": "A"})
    run_once()
    report = client.get(f"/api/matches/{match_id}/analyses/A/report").json()
    assert {k["round"]: k["reasons"] for k in report["key_rounds"]} == {
        2: [{"key": "upset_by", "buy": "half"}],
        3: [{"key": "upset_win"}, {"key": "full_upset_before"}],
        5: [{"key": "upset_by", "buy": "force"}],
        9: [{"key": "upset_by", "buy": "force"}],
        14: [{"key": "lost_pistol"}],
    }
