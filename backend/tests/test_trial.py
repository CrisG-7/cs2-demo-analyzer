"""DeepSeek 摘要试跑（SPEC-002 D1 至 D7）。全部用假的回复，不联网、不花钱。"""

import json
from datetime import datetime, timedelta, timezone

import httpx2
import pytest

from ai.trial.citations import check_output
from ai.trial.match_data import build_match_data
from ai.trial.pricing import MICRO, cost_micro, load_config
from ai.trial.prompts import build_messages
from ai.trial.run import CallFailed, Reply, StopRun, deepseek_sender, main, read_key, run_trial
from analysis.checklist import load_match
from tests.match_factory import ALL_STEAM_IDS, RoundSpec, make_match

FAKE_KEY = "sk-test-0123456789abcdef"
BEIJING = timezone(timedelta(hours=8))
# 2026-12-14 是周一
MONDAY_10AM = datetime(2026, 12, 14, 10, 0, tzinfo=BEIJING)
MONDAY_8PM = datetime(2026, 12, 14, 20, 0, tzinfo=BEIJING)


@pytest.fixture
def results_dir(tmp_path):
    specs = [RoundSpec(entry_seconds=20.0)] * 5 + [RoundSpec(winner="B", win_reason="terrorists_win", entry_seconds=60.0)] * 3
    for name in ("m1", "m2", "m3"):
        make_match(tmp_path / "matches" / name, specs)
    return tmp_path


@pytest.fixture
def config():
    return load_config()


def good_reply(text=None, input_tokens=4000, cache=1000, output=600):
    text = text or json.dumps(
        {"points": [{"text": "第 2 回合快攻", "rounds": [2]}, {"text": "经济局容易输", "rounds": [6, 99]}, {"text": "没有依据", "rounds": []}], "note": ""},
        ensure_ascii=False,
    )
    return Reply(text=text, input_tokens=input_tokens, cache_read_tokens=cache, output_tokens=output)


# ---- 引用检查（D1、D2）----


def test_citation_check_flags_missing_rounds_and_points_without_rounds():
    result = check_output(good_reply().text, set(range(1, 9)))
    assert result.parsed
    assert result.point_count == 3
    assert result.without_rounds == 1
    assert result.missing == [99]
    assert result.points[1].missing_rounds == [99]


def test_citation_check_reads_fenced_json_and_rounds_in_text():
    text = '好的：\n```json\n{"points": [{"text": "第 30 回合和 round 3 都是快攻", "rounds": ["3"]}], "note": "数据不够判断道具"}\n```'
    result = check_output(text, set(range(1, 9)))
    assert result.parsed and result.point_count == 1
    assert result.points[0].rounds == [3]
    assert result.points[0].missing_text_rounds == [30]
    assert result.missing == [30]
    assert result.note == "数据不够判断道具"


def test_citation_check_reports_unparseable_output():
    result = check_output("1. 多打 B 点\n2. 注意狙击手", {1, 2})
    assert not result.parsed and result.point_count == 0
    assert "JSON" in result.error


# ---- 费用（D3）----


def test_peak_and_off_peak_windows(config):
    assert config.is_peak(MONDAY_10AM)
    assert config.is_peak(datetime(2026, 12, 14, 17, 59, tzinfo=BEIJING))
    assert not config.is_peak(datetime(2026, 12, 14, 18, 0, tzinfo=BEIJING))
    assert not config.is_peak(datetime(2026, 12, 14, 12, 30, tzinfo=BEIJING))
    assert not config.is_peak(MONDAY_8PM)
    assert not config.is_peak(datetime(2026, 12, 19, 10, 0, tzinfo=BEIJING))  # 周六
    assert config.is_peak(datetime(2026, 12, 14, 2, 0, tzinfo=timezone.utc))  # 北京时间 10:00


def test_cost_uses_price_table(config):
    # flash 高峰：命中缓存 0.04、未命中 2、输出 8 元 / 百万 tokens
    assert cost_micro(config, "deepseek-flash", True, cache_hit=1_000_000, cache_miss=1_000_000, output=1_000_000) == round(10.04 * MICRO)
    # v4-pro 空闲：0.15、4.5、13.5
    assert cost_micro(config, "deepseek-v4-pro", False, cache_hit=10_000, cache_miss=20_000, output=1_000) == round((1500 + 90_000 + 13_500))


def test_each_call_records_tokens_time_and_cost(results_dir, config):
    trial = run_trial(results_dir, ["m1"], config, lambda model, system, user: good_reply(), now=lambda: MONDAY_10AM, progress=lambda s: None)
    assert [c.status for c in trial.calls] == ["ok"] * 4
    flash = trial.calls[0]
    assert flash.peak is True
    assert flash.total_input == 5000 and flash.reply.cache_read_tokens == 1000 and flash.reply.output_tokens == 600
    assert flash.cost_micro == cost_micro(config, "deepseek-flash", True, 1000, 4000, 600)
    assert trial.total_micro == sum(c.cost_micro for c in trial.calls)


def test_full_run_is_three_matches_two_models_two_languages(results_dir, config):
    seen = []

    def send(model, system, user):
        seen.append((model, "用中文回答" in system))
        return good_reply()

    trial = run_trial(results_dir, ["m1", "m2", "m3"], config, send, now=lambda: MONDAY_8PM, progress=lambda s: None)
    assert len(trial.calls) == 12
    assert sorted(set(seen)) == [("deepseek-flash", False), ("deepseek-flash", True), ("deepseek-v4-pro", False), ("deepseek-v4-pro", True)]


# ---- 费用上限（D6）----


def test_stops_when_cost_cap_is_reached(results_dir, config, tmp_path):
    # 每次 2 元：flash 空闲时段输出 4 元 / 百万 tokens
    expensive = good_reply(input_tokens=0, cache=0, output=500_000)
    trial = run_trial(results_dir, ["m1", "m2", "m3"], config, lambda m, s, u: expensive, now=lambda: MONDAY_8PM, progress=lambda s: None)
    done = [c for c in trial.calls if c.status == "ok"]
    skipped = [c for c in trial.calls if c.status == "skipped"]
    assert trial.total_micro >= config.cost_cap_micro
    assert len(done) < 12 and len(done) + len(skipped) == 12
    assert "已达到上限" in trial.stopped_reason


def test_cost_cap_run_still_writes_finished_results(results_dir, monkeypatch, capsys):
    expensive = good_reply(input_tokens=0, cache=0, output=2_000_000)
    code = main(
        [str(results_dir), "--match", "m1", "--match", "m2"],
        environ={"DEEPSEEK_API_KEY": FAKE_KEY},
        sender_factory=lambda cfg, key: (lambda m, s, u: expensive),
    )
    assert code == 0
    report = (results_dir / "摘要试跑报告.md").read_text(encoding="utf-8")
    assert "提前停止" in report and "未调用" in report
    assert report.count("| 完成 |") >= 1
    assert "总费用" in report


def test_single_failed_call_is_recorded_and_run_continues(results_dir, config):
    calls = iter([CallFailed("接口返回 500：服务器错误"), good_reply(), good_reply(), good_reply()])

    def send(model, system, user):
        item = next(calls)
        if isinstance(item, Exception):
            raise item
        return item

    trial = run_trial(results_dir, ["m1"], config, send, now=lambda: MONDAY_8PM, progress=lambda s: None)
    assert [c.status for c in trial.calls] == ["failed", "ok", "ok", "ok"]
    assert "500" in trial.calls[0].reason


# ---- 发给模型的内容（D4）----


def test_model_input_has_no_steam_id(results_dir):
    data = build_match_data(load_match(results_dir / "matches" / "m1"))
    for language in ("zh", "en"):
        system, user = build_messages(data, language)
        for sid in ALL_STEAM_IDS:
            assert sid not in system and sid not in user
        assert "steam" not in user.lower()
    names = {p["name"] for p in data["players"]}
    assert names == {"A1", "A2", "A3", "A4", "A5", "B1", "B2", "B3", "B4", "B5"}


def test_glossary_says_values_are_after_buying(results_dir):
    data = build_match_data(load_match(results_dir / "matches" / "m1"))
    _, zh = build_messages(data, "zh")
    _, en = build_messages(data, "en")
    assert "买完以后" in zh and "冻结时间结束时的人均" not in zh
    assert "after the buy period" in en and "at freeze-time end" not in en


def test_model_input_has_the_agreed_fields(results_dir):
    data = build_match_data(load_match(results_dir / "matches" / "m1"))
    assert data["teams"]["A"]["final_score"] == 5 and data["teams"]["B"]["final_score"] == 3
    r = data["rounds"][0]
    assert {"winner", "A_buy", "B_buy", "T_tempo", "A_side"} <= set(r)
    p = next(p for p in data["players"] if p["name"] == "A1")
    assert {"kills", "deaths", "first_kills", "first_deaths", "sniper_kills", "grenades_thrown"} <= set(p)
    assert p["first_kills"] == 8 and p["sniper_kills"] == 8


# ---- key（D5、D7）----


def test_no_key_stops_with_one_sentence(results_dir, capsys):
    code = main([str(results_dir), "--match", "m1"], environ={})
    err = capsys.readouterr().err
    assert code == 1
    assert "没有 DeepSeek key" in err and len(err.strip().splitlines()) == 1
    assert not (results_dir / "摘要试跑报告.md").exists()


def test_env_file_without_key(results_dir, tmp_path, capsys):
    env = tmp_path / ".env"
    env.write_text("OTHER=1\n", encoding="utf-8")
    assert main([str(results_dir), "--match", "m1", "--env-file", str(env)], environ={}) == 1
    assert "没有 DEEPSEEK_API_KEY" in capsys.readouterr().err
    assert main([str(results_dir), "--match", "m1", "--env-file", str(tmp_path / "missing.env")], environ={}) == 1
    assert "找不到 .env 文件" in capsys.readouterr().err


def test_env_file_is_read(tmp_path):
    env = tmp_path / ".env"
    env.write_text(f"DEEPSEEK_API_KEY={FAKE_KEY}\n", encoding="utf-8")
    assert read_key(env, {}) == FAKE_KEY
    assert read_key(None, {"DEEPSEEK_API_KEY": FAKE_KEY}) == FAKE_KEY


def _mock_sender(handler):
    return lambda cfg, key: deepseek_sender(cfg, key, http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))


def test_invalid_key_stops_and_key_is_not_printed(results_dir, capsys):
    def handler(request):
        return httpx2.Response(401, json={"error": {"message": f"Authentication Fails, Your api key: {FAKE_KEY} is invalid", "type": "authentication_error"}})

    code = main([str(results_dir), "--match", "m1"], environ={"DEEPSEEK_API_KEY": FAKE_KEY}, sender_factory=_mock_sender(handler))
    out = capsys.readouterr()
    assert code == 1
    assert "key 无效" in out.err and len(out.err.strip().splitlines()) == 1
    assert FAKE_KEY not in out.err + out.out
    assert not (results_dir / "摘要试跑报告.md").exists()


def test_real_request_format_and_key_never_in_report(results_dir, capsys):
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        assert str(request.url) == "https://api.deepseek.com/anthropic/v1/messages"
        if len(bodies) == 2:
            return httpx2.Response(500, json={"error": {"message": f"boom {FAKE_KEY}", "type": "api_error"}})
        return httpx2.Response(
            200,
            json={
                "id": "msg_1", "type": "message", "role": "assistant", "model": bodies[-1]["model"], "stop_reason": "end_turn", "stop_sequence": None,
                "content": [{"type": "text", "text": good_reply().text}],
                "usage": {"input_tokens": 3000, "cache_read_input_tokens": 1200, "cache_creation_input_tokens": 0, "output_tokens": 400},
            },
        )

    code = main([str(results_dir), "--match", "m1"], environ={"DEEPSEEK_API_KEY": FAKE_KEY}, sender_factory=_mock_sender(handler))
    out = capsys.readouterr()
    assert code == 0
    assert len(bodies) == 4
    assert all(b["thinking"] == {"type": "disabled"} for b in bodies)
    assert {b["model"] for b in bodies} == {"deepseek-flash", "deepseek-v4-pro"}
    report = (results_dir / "摘要试跑报告.md").read_text(encoding="utf-8")
    assert FAKE_KEY not in report and FAKE_KEY not in out.out + out.err
    assert "失败：接口返回 500" in report
    assert "4200（1200）" in report  # 输入 tokens 含命中缓存的部分
    assert report.count("不存在：99") == 3
