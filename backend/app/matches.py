"""比赛、分析进度、报告和回合详情的接口。

队伍都用 A / B；没有正式队名时 name 是 null，由前端显示「队伍 A / 队伍 B」。
失败只返回代码。
"""

import json
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy import Connection, Row, text

from analysis.advanced import DETAIL_ERRORS, detail_revision, restore_advanced
from analysis.report import round_detail, up_to_date
from analysis.research import research
from analysis.heat import heat_for_player
from analysis.replay import replay_data
from analysis.throws import throws_data, throw_data
from app.errors import AppError
from db.engine import data_dir, transaction
from worker import jobs, tasks

router = APIRouter(prefix="/api/matches")

RECENT_LIMIT = 50
# 服务器给的默认队名，不当作真队名
DEFAULT_TEAM_NAMES = {"TEAM A", "TEAM B"}

# 进度页的 5 个步骤
STEPS = ("upload", "roster", tasks.PARSE, tasks.ECONOMY, tasks.REPORT)


def real_team_name(name: str) -> str | None:
    return None if name.strip().upper() in DEFAULT_TEAM_NAMES | {""} else name


# ---------------------------------------------------------------------------
# 查询
# ---------------------------------------------------------------------------


def find_match(connection: Connection, public_id: str) -> Row:
    match = connection.execute(text("SELECT * FROM matches WHERE public_id = :id"), {"id": public_id}).first()
    if match is None:
        raise AppError(404, "not_found")
    return match


def find_teams(connection: Connection, match_id: int) -> dict[str, Row]:
    rows = connection.execute(text("SELECT * FROM match_teams WHERE match_id = :id ORDER BY team_key"), {"id": match_id})
    return {row.team_key: row for row in rows}


def find_analysis(connection: Connection, match: Row, team: str) -> Row:
    analysis = connection.execute(
        text("""
            SELECT analyses.* FROM analyses JOIN match_teams ON match_teams.id = analyses.focus_team_id
            WHERE analyses.match_id = :match AND match_teams.team_key = :team
        """),
        {"match": match.id, "team": team},
    ).first()
    if analysis is None:
        raise AppError(404, "not_found")
    return analysis


def match_summary(match: Row, teams: dict[str, Row]) -> dict[str, Any]:
    return {
        "id": match.public_id,
        "map": match.map_name,
        "filename": match.original_filename,
        "uploaded_at": match.created_at,
        "teams": {key: {"name": real_team_name(team.name)} for key, team in teams.items()},
    }


# ---------------------------------------------------------------------------
# 最近的分析
# ---------------------------------------------------------------------------


@router.get("")
def recent() -> dict[str, Any]:
    """最新的 50 条，每条是一场比赛加一个研究对象；还没选队伍的比赛单独一条。"""
    with transaction() as connection:
        rows = connection.execute(
            text("""
                SELECT matches.*, match_teams.team_key AS focus, analyses.status AS analysis_status,
                    analyses.failure_code AS analysis_failure
                FROM matches
                LEFT JOIN analyses ON analyses.match_id = matches.id
                LEFT JOIN match_teams ON match_teams.id = analyses.focus_team_id
                WHERE matches.status <> 'expired'
                ORDER BY matches.created_at DESC, matches.id DESC, analyses.id DESC
                LIMIT :limit
            """),
            {"limit": RECENT_LIMIT},
        ).all()
        teams = {row.id: find_teams(connection, row.id) for row in rows}
    items = []
    for row in rows:
        if row.analysis_status is None:
            failed = row.status == "failed"
            status, failure = ("failed", row.failure_code) if failed else ("awaiting_team", None)
        else:
            status = {"ready": "ready", "failed": "failed"}.get(row.analysis_status, "analyzing")
            failure = row.analysis_failure if status == "failed" else None
        items.append({**match_summary(row, teams[row.id]), "focus": row.focus, "status": status, "failure": failure})
    return {"items": items}


# ---------------------------------------------------------------------------
# 名单和选队伍
# ---------------------------------------------------------------------------


@router.get("/{public_id}")
def match_detail(public_id: str) -> dict[str, Any]:
    """名单。status 是 reading（正在读取名单）、ready（可以选队伍）或 failed（名单没读出来）。"""
    with transaction() as connection:
        match = find_match(connection, public_id)
        teams = find_teams(connection, match.id)
        players = connection.execute(
            text("SELECT team_id, name FROM match_players WHERE match_id = :id ORDER BY id"), {"id": match.id}
        ).all()
    summary = match_summary(match, teams)
    for key, team in teams.items():
        summary["teams"][key]["players"] = [p.name for p in players if p.team_id == team.id]
    if teams:
        status, failure = "ready", None
    elif match.status == "failed":
        status, failure = "failed", match.failure_code
    else:
        status, failure = "reading", None
    return {**summary, "status": status, "failure": failure, "steps": progress_steps(match, teams, None, None)}


class AnalysisRequest(BaseModel):
    team: Literal["A", "B"]


@router.post("/{public_id}/analyses")
def start_analysis(public_id: str, body: AnalysisRequest, response: Response) -> dict[str, str]:
    """选好研究哪一方，或换成另一方。已经有这一方的分析就直接返回；失败过的重新排队。"""
    with transaction(write=True) as connection:
        match = find_match(connection, public_id)
        teams = find_teams(connection, match.id)
        if not teams:
            raise AppError(409, "not_ready")
        existing = connection.execute(
            text("SELECT id, status FROM analyses WHERE match_id = :match AND focus_team_id = :team"),
            {"match": match.id, "team": teams[body.team].id},
        ).first()
        if existing is not None and existing.status != "failed":
            return {"status": existing.status}
        if existing is None:
            analysis_id = connection.execute(
                text("INSERT INTO analyses (match_id, focus_team_id) VALUES (:match, :team)"),
                {"match": match.id, "team": teams[body.team].id},
            ).lastrowid
        else:
            analysis_id = existing.id
            connection.execute(
                text("UPDATE analyses SET status = 'queued', failure_code = NULL WHERE id = :id"), {"id": analysis_id}
            )
        jobs.add(connection, jobs.ANALYZE, match.id, analysis_id)
    response.status_code = 201
    return {"status": "queued"}


# ---------------------------------------------------------------------------
# 进度
# ---------------------------------------------------------------------------


@router.get("/{public_id}/analyses/{team}")
def analysis_progress(public_id: str, team: Literal["A", "B"]) -> dict[str, Any]:
    """status 是 running、ready 或 failed；steps 是 5 个步骤各自的状态。"""
    with transaction() as connection:
        match = find_match(connection, public_id)
        teams = find_teams(connection, match.id)
        analysis = find_analysis(connection, match, team)
        job = connection.execute(
            text("SELECT * FROM jobs WHERE analysis_id = :id ORDER BY id DESC LIMIT 1"), {"id": analysis.id}
        ).first()
    return {
        **match_summary(match, teams),
        "focus": team,
        "status": {"ready": "ready", "failed": "failed"}.get(analysis.status, "running"),
        "failure": analysis.failure_code if analysis.status == "failed" else None,
        "steps": progress_steps(match, teams, analysis, job),
    }


def progress_steps(match: Row, teams: dict[str, Row], analysis: Row | None, job: Row | None) -> list[dict[str, Any]]:
    """每个步骤的状态：done、running、waiting 或 failed。"""
    states = dict.fromkeys(STEPS, "waiting")
    states["upload"] = "done"
    if teams:
        states["roster"] = "done"
    else:
        states["roster"] = "failed" if match.status == "failed" else "running"
    if analysis is not None and analysis.status == "ready":
        states = dict.fromkeys(STEPS, "done")
    elif analysis is not None and job is not None:
        # 已经有比赛明细时（换成另一方、重试），解析这一步直接算完成
        if match.parquet_dir is not None:
            states[tasks.PARSE] = "done"
        current = job.step if job.step in STEPS else next(s for s in STEPS if states[s] == "waiting")
        for step in STEPS[: STEPS.index(current)]:
            states[step] = "done"
        if job.status == "failed":
            states[current] = "failed"
        elif job.status == "running":
            states[current] = "running"
    steps = [{"key": key, "status": status, "elapsed_seconds": None} for key, status in states.items()]
    if states[tasks.PARSE] == "running":
        started = datetime.fromisoformat(job.started_at)
        steps[STEPS.index(tasks.PARSE)]["elapsed_seconds"] = int((datetime.now(UTC) - started).total_seconds())
    return steps


# ---------------------------------------------------------------------------
# 报告和回合详情
# ---------------------------------------------------------------------------


@router.get("/{public_id}/analyses/{team}/report")
def report(public_id: str, team: Literal["A", "B"]) -> dict[str, Any]:
    """读取概览、经济、选手及地图。旧版报告首次读取时从本场明细补算。"""
    with transaction() as connection:
        match = find_match(connection, public_id)
        teams = find_teams(connection, match.id)
        analysis = find_analysis(connection, match, team)
    if analysis.status != "ready":
        raise AppError(409, "not_ready")
    summary = match_summary(match, teams)
    for key, row in teams.items():
        summary["teams"][key]["score"] = row.final_score
    overview = json.loads(match.overview_json)
    base = up_to_date(json.loads(analysis.report_json), overview, team)
    directory = data_dir() / match.parquet_dir if match.parquet_dir else None
    summary.update(research(directory, overview, team))
    revision = detail_revision(directory)
    cached = base.pop("_details", None)
    base.pop("_v9", None)
    if revision is not None and cached == revision and "players" in base and analysis.advanced_json:
        advanced = json.loads(analysis.advanced_json)
    else:
        # 两队各自核对明细，失效后同步重建选手卡和逐回合依据。文件状态只存本地。
        sources = tasks.legacy_routes(match.id, overview)
        base["players"], advanced = restore_advanced(directory, team, sources)
        if advanced.get("unavailable") or revision is None or revision != detail_revision(directory):
            return {**summary, "focus": team, **overview, **base, "advanced": advanced}
        with transaction(write=True) as connection:
            connection.execute(
                text("""UPDATE analyses SET report_json=:base, advanced_json=:advanced
                        WHERE id=:id AND status='ready' AND report_json=:previous"""),
                {"id": analysis.id, "previous": analysis.report_json,
                 "base": json.dumps({**base, **sources.cache(), "_details": revision}, ensure_ascii=False),
                 "advanced": json.dumps(advanced, ensure_ascii=False)},
            )
    return {**summary, "focus": team, **overview, **base, "advanced": advanced}


@router.get("/{public_id}/rounds/{round_num}")
def round_info(public_id: str, round_num: int) -> dict[str, Any]:
    with transaction() as connection:
        match = find_match(connection, public_id)
    try:
        detail = round_detail(data_dir() / match.parquet_dir, round_num) if match.parquet_dir else None
    except DETAIL_ERRORS as exc:
        raise AppError(503, "not_ready") from exc
    if detail is None:
        raise AppError(404, "not_found")
    return detail


def _analysis_data(public_id, read, *args):
    """各页独立按需读取，客户端的局号、身份和投掷标识均不参与路径拼接。"""
    with transaction() as connection:
        match = find_match(connection, public_id)
    if not match.parquet_dir:
        raise AppError(409, "not_ready")
    try:
        result = read(data_dir() / match.parquet_dir, *args)
    except DETAIL_ERRORS as exc:
        raise AppError(503, "not_ready") from exc
    if result is None:
        raise AppError(404, "not_found")
    return result


@router.get("/{public_id}/replay/{round_num}")
def replay(public_id: str, round_num: int):
    return _analysis_data(public_id, replay_data, round_num)


@router.get("/{public_id}/heat/{sid}")
def heat(public_id: str, sid: str):
    return _analysis_data(public_id, heat_for_player, sid)


@router.get("/{public_id}/throws")
def throw_list(public_id: str):
    return _analysis_data(public_id, throws_data)


@router.get("/{public_id}/throws/{throw_id}")
def trajectory(public_id: str, throw_id: str):
    return _analysis_data(public_id, throw_data, throw_id)
