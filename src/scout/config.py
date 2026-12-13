"""Tunable numbers in one place. Load overrides from a YAML file with Settings.load(path)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel


class Weights(BaseModel):
    fit: float = 0.35
    quality: float = 0.25
    risk: float = 0.20  # applied as (1 - fraud score)
    price: float = 0.20  # target CPF / forecast CPF, capped at 1


class Settings(BaseModel):
    weights: Weights = Weights()
    exclude_high_risk: bool = True
    # Price forecast
    follow_rate: float = 0.008  # share of post viewers who subscribe to the advertised channel
    default_cpm: float = 6.0
    cpm_by_category: dict[str, float] = {
        "personal_finance": 9.0, "crypto": 14.0, "tech": 7.0, "fitness": 5.0, "travel": 4.0, "cooking": 3.5,
    }
    reach_discount: dict[str, float] = {"low": 1.0, "medium": 0.7, "high": 0.3}
    # Fraud thresholds
    spike_min_jump: float = 0.08  # one-day growth that counts as a spike
    spike_mention_window_days: int = 2
    flat_views_cv: float = 0.08
    low_er: float = 0.04
    lowish_er: float = 0.07
    known_farms: list[str] = ["promo_farm_1", "promo_farm_2", "boost_exchange", "sub4sub_hub"]
    repost_share_flag: float = 0.25
    # Discovery
    expand_similar_from: int = 10
    llm_fit_top_n: int = 150  # only the best lexical matches go to the LLM
    llm_batch_size: int = 25
    cache_ttl_hours: int = 24

    @classmethod
    def load(cls, path: str | Path | None) -> "Settings":
        if not path:
            return cls()
        return cls.model_validate(yaml.safe_load(Path(path).read_text()) or {})
