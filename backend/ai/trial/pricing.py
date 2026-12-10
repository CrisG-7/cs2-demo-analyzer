"""试跑的配置、高峰时段判断和费用计算。费用以微元（百万分之一元）为单位。"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

CONFIG_PATH = Path(__file__).with_name("config.toml")
MICRO = 1_000_000


@dataclass(frozen=True)
class Config:
    raw: dict[str, Any]

    @property
    def base_url(self) -> str:
        return self.raw["base_url"]

    @property
    def models(self) -> list[str]:
        return list(self.raw["models"])

    @property
    def languages(self) -> list[str]:
        return list(self.raw["languages"])

    @property
    def max_tokens(self) -> int:
        return int(self.raw["max_tokens"])

    @property
    def timeout_seconds(self) -> float:
        return float(self.raw["timeout_seconds"])

    @property
    def cost_cap_micro(self) -> int:
        return round(float(self.raw["cost_cap_yuan"]) * MICRO)

    def prices(self, model: str, peak: bool) -> dict[str, float]:
        return self.raw["prices"][model]["peak" if peak else "off_peak"]

    def is_peak(self, when: datetime) -> bool:
        p = self.raw["peak"]
        local = when.astimezone(timezone(timedelta(hours=p["utc_offset_hours"])))
        if local.isoweekday() not in p["weekdays"]:
            return False
        hhmm = local.strftime("%H:%M")
        return any(start <= hhmm < end for start, end in p["windows"])


def load_config(path: Path = CONFIG_PATH) -> Config:
    with path.open("rb") as f:
        return Config(tomllib.load(f))


def cost_micro(config: Config, model: str, peak: bool, cache_hit: int, cache_miss: int, output: int) -> int:
    """按价格表算一次调用的费用。价格单位是元 / 百万 tokens，正好等于微元 / token。"""
    p = config.prices(model, peak)
    return round(cache_hit * p["cache_hit"] + cache_miss * p["cache_miss"] + output * p["output"])


def yuan(micro: int) -> str:
    return f"{micro / MICRO:.4f} 元"
