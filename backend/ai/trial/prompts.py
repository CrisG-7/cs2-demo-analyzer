"""试跑用的提示词，中文和英文各一份。"""

from __future__ import annotations

from typing import Any

from analysis import rules
from ai.trial.match_data import to_prompt_json

_GLOSSARY_ZH = f"""字段说明：
- A = 第一回合打 CT 的队伍，整场不变；A_side 是 A 在这一回合的阵营（CT 或 T）。
- winner：这一回合的胜方（A 或 B）；win_reason：获胜方式（ct_win = T 全部阵亡，terrorists_win = CT 全部阵亡，bomb_defused = 拆除炸弹，target_bombed = 炸弹爆炸，target_saved = 时间耗尽）。
- A_buy / B_buy：购买类型。pistol = 手枪局（第 {"、".join(map(str, sorted(rules.PISTOL_ROUNDS)))} 回合）；手枪局后一回合（第 {"、".join(map(str, sorted(rules.PISTOL_FOLLOWUP_ROUNDS)))} 回合）赢下手枪局的一方一律为 full；其余按买完以后（购买时间结束时，不算捡来的枪和击杀奖励）的人均装备价值（*_equipment_per_player）和人均剩余金钱（*_money_per_player）：full（全起）人均装备 ≥ ${rules.FULL_MIN_EQUIPMENT:,}；eco 人均装备 < ${rules.ECO_MAX_EQUIPMENT:,}；介于两者之间时，人均剩余金钱 ≥ ${rules.HALF_MIN_MONEY:,} 为 half（半起），否则为 force（强起）。
- T_tempo：这一回合 T 方的节奏，按进点用时（T_entry_seconds，从冻结时间结束算起）。进点 = 下面三种情况最早出现的一刻：带 C4 的 T 进入包点区域；至少 {rules.ENTRY_MIN_T_IN_SITE} 名存活的 T 同时在同一个包点区域（带不带 C4 都算）；开始下包：fast 快攻 ≤{rules.FAST_MAX_SECONDS:g} 秒，normal 常规 ≤{rules.NORMAL_MAX_SECONDS:g} 秒，slow 慢打超过 {rules.NORMAL_MAX_SECONDS:g} 秒，no_entry 三种情况都没出现。
- bomb_site：下包点（A 或 B），没下包为 null；score_after：这一回合结束后的比分（A:B）。
- players：每名选手全场的 kills（击杀）、deaths（死亡）、first_kills（首杀）、first_deaths（首死）、sniper_kills（狙击枪击杀）、grenades_thrown（各类道具投掷数）。"""

_GLOSSARY_EN = f"""Field notes:
- A = the team that played CT in round 1; it keeps this label all match. A_side is A's side in that round (CT or T).
- winner: the round winner (A or B). win_reason: ct_win = all Ts dead, terrorists_win = all CTs dead, bomb_defused, target_bombed, target_saved = time ran out.
- A_buy / B_buy: buy type. pistol = pistol round (rounds {", ".join(map(str, sorted(rules.PISTOL_ROUNDS)))}); in the round right after a pistol round (rounds {", ".join(map(str, sorted(rules.PISTOL_FOLLOWUP_ROUNDS)))}) the team that won the pistol round is always full; otherwise by equipment value per player (*_equipment_per_player) and money left per player (*_money_per_player) after the buy period (picked-up weapons and kill rewards not counted): full if equipment ≥ ${rules.FULL_MIN_EQUIPMENT:,}; eco if equipment < ${rules.ECO_MAX_EQUIPMENT:,}; in between, half if money ≥ ${rules.HALF_MIN_MONEY:,}, otherwise force.
- T_tempo: the T side's pace, by the entry time (T_entry_seconds, from freeze-time end). Entry = the earliest of: the bomb carrier enters a bombsite; at least {rules.ENTRY_MIN_T_IN_SITE} living Ts are in the same bombsite at once (with or without the bomb); the plant starts: fast ≤{rules.FAST_MAX_SECONDS:g}s, normal ≤{rules.NORMAL_MAX_SECONDS:g}s, slow over {rules.NORMAL_MAX_SECONDS:g}s, no_entry = none of these happened.
- bomb_site: where the bomb was planted (A or B), null if not planted. score_after: score after the round (A:B).
- players: each player's match totals: kills, deaths, first_kills, first_deaths, sniper_kills, grenades_thrown by type."""

SYSTEM = {
    "zh": "你是 CS2 战术分析助手。只根据用户给出的比赛数据作答，不使用数据以外的信息，不编造回合号和数字。用中文回答。",
    "en": "You are a CS2 tactics analyst. Answer only from the match data the user gives you. Do not use outside information and do not invent round numbers or figures. Answer in English.",
}

_TASK = {
    "zh": """下面是一场 CS2 比赛的数据。研究对象是队伍 {team}（{name}），对手是队伍 {other}。

请写 3 到 5 条“怎么打队伍 {team}”的要点。每条附上作为依据的回合号，回合号只能是数据里存在的回合（1 至 {n}）。只用给出的数据；数据不够支撑结论时，直接在 note 里说明，不要猜。

只输出一个 JSON 对象，不要输出别的内容：
{{"points": [{{"text": "要点", "rounds": [3, 7]}}], "note": "数据不够时的说明，没有就留空字符串"}}

{glossary}

比赛数据：
{data}""",
    "en": """Below is the data of one CS2 match. The team to study is team {team} ({name}); the opponent is team {other}.

Write 3 to 5 key points on how to play against team {team}. Give each point the round numbers that support it; use only rounds that exist in the data (1 to {n}). Use only the data given. If the data is not enough to support a conclusion, say so in "note" instead of guessing.

Output a single JSON object and nothing else:
{{"points": [{{"text": "the point", "rounds": [3, 7]}}], "note": "what the data cannot support, or an empty string"}}

{glossary}

Match data:
{data}""",
}


def build_messages(data: dict[str, Any], language: str) -> tuple[str, str]:
    """返回 (system, user)。"""
    team = data["research_team"]
    other = data["opponent_team"]
    user = _TASK[language].format(
        team=team,
        other=other,
        name=data["teams"][team]["name"],
        n=data["round_count"],
        glossary=_GLOSSARY_ZH if language == "zh" else _GLOSSARY_EN,
        data=to_prompt_json(data),
    )
    return SYSTEM[language], user
