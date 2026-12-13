"""Data shapes: the brief that comes in, channel data, and the scored shortlist that goes out."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class Brief(BaseModel):
    product: str = Field(description="What is being advertised.")
    topic: str = Field(description="Topic or niche, e.g. 'personal finance apps'.")
    audience: str = Field(description="Who the ad is for, in plain words.")
    language: str = Field(default="en", description="ISO code of the channel language wanted, e.g. 'en', 'ru'.")
    geo: str | None = Field(default=None, description="Country code, e.g. 'IN', or None for any.")
    keywords: list[str] = Field(default_factory=list, description="Extra search keywords.")
    total_budget: float = Field(description="Total spend for the campaign, in USD.")
    max_price_per_post: float = Field(description="Most the client will pay for one post, in USD.")
    target_cpf: float = Field(description="Target cost per new follower/subscriber of the client, in USD.")
    shortlist_size: int = Field(default=50, ge=1, le=500)


class Post(BaseModel):
    id: int
    date: datetime
    text: str = ""
    views: int | None = None
    forwards: int | None = None
    is_ad: bool | None = None  # None = unknown; detected from text when not given
    forwarded_from: str | None = None  # username of the source channel for reposts
    mentions: list[str] = Field(default_factory=list)  # @usernames mentioned


class SubscriberPoint(BaseModel):
    day: date
    subscribers: int


class Channel(BaseModel):
    username: str
    title: str
    description: str = ""
    language: str | None = None
    country: str | None = None
    category: str | None = None
    subscribers: int
    created: date | None = None
    posts: list[Post] = Field(default_factory=list)
    subscriber_history: list[SubscriberPoint] = Field(default_factory=list)
    inbound_mentions: list[SubscriberPoint] = Field(
        default_factory=list, description="Days on which other channels mentioned this one (subscribers field unused)."
    )
    price_per_post: float | None = Field(default=None, description="USD, from a catalog or entered by hand.")
    historical_cpf: float | None = Field(default=None, description="Measured CPF from past campaigns, USD.")
    source: str = "unknown"
    fetched_at: datetime | None = None


class Quality(BaseModel):
    avg_views: float | None
    er: float | None  # average views / subscribers
    err: float | None  # (views + forwards) / subscribers, per post average
    view_cv: float | None  # coefficient of variation of post views
    ad_share: float | None
    posts_per_day: float | None
    age_days: int | None
    growth_30d: float | None  # relative subscriber growth over the last 30 days
    score: float  # 0..1
    notes: list[str] = []


class Fraud(BaseModel):
    risk: str  # low | medium | high
    score: float  # 0..1, higher = riskier
    reasons: list[str] = []


class Price(BaseModel):
    price_per_post: float | None
    price_source: str  # catalog | manual | estimated | unknown
    cpm: float | None
    expected_followers: float | None
    cpf: float | None
    cpf_source: str  # historical | estimated | unknown


class Fit(BaseModel):
    score: float  # 0..1
    topic: str | None = None
    method: str  # llm | lexical
    reason: str | None = None


class ScoredChannel(BaseModel):
    username: str
    title: str
    subscribers: int
    score: float  # 0..100
    rank: int = 0
    fit: Fit
    quality: Quality
    fraud: Fraud
    price: Price
    within_limits: bool
    in_budget_plan: bool = False
    components: dict[str, float]  # weighted contributions, for explainability
    explanation: str


class Shortlist(BaseModel):
    brief: Brief
    channels: list[ScoredChannel]
    considered: int
    excluded: dict[str, int] = {}
    flagged: list[ScoredChannel] = []  # dropped as high fraud risk, with reasons, so a buyer can check them
    budget_plan_total: float = 0.0
    elapsed_seconds: float = 0.0
    llm_cost_usd: float = 0.0
