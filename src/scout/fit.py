"""How well a channel's topic and audience fit the brief.

Two passes:
1. Lexical: TF-IDF cosine between the brief and each channel's title, description and recent
   posts. Free, fast, works offline, and decides which channels go to step 2.
2. LLM (Claude): classifies each channel's topic and scores audience fit 0-100 with a reason,
   in batches. Used when an Anthropic credential is available.
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel, Field
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .models import Brief, Channel, Fit

MODEL = os.environ.get("SCOUT_MODEL", "claude-opus-5-5")
PRICE_PER_MTOK = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}


def brief_text(b: Brief) -> str:
    return " ".join([b.product, b.topic, b.audience, *b.keywords])


def channel_text(c: Channel, posts: int = 15) -> str:
    return " ".join([c.title, c.description, (c.category or "").replace("_", " "), *[p.text for p in c.posts[:posts]]])


def lexical(brief: Brief, channels: list[Channel]) -> dict[str, Fit]:
    if not channels:
        return {}
    docs = [brief_text(brief)] + [channel_text(c) for c in channels]
    m = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True).fit_transform(docs)
    sims = cosine_similarity(m[0], m[1:])[0]
    top = max(sims.max(), 1e-9)
    return {c.username: Fit(score=round(float(s / top), 4), method="lexical") for c, s in zip(channels, sims)}


class _Judgement(BaseModel):
    username: str
    topic: str = Field(description="The channel's main topic in 2-5 words.")
    fit: int = Field(description="0-100: how well this channel's audience matches the brief's audience and product.")
    reason: str = Field(description="One sentence a media buyer can check.")


class _Batch(BaseModel):
    channels: list[_Judgement]


SYSTEM = """You help a media buyer choose Telegram channels for an ad. For each channel, name its main
topic and score 0-100 how well its audience matches the advertiser's target audience and product.
90+: the audience is exactly who the brief targets. 60-89: closely related. 30-59: partly related.
Below 30: unrelated. Judge only from the channel text given. The reason must point at what in the
channel text supports the score. Return one entry per channel, using the exact usernames given."""


def llm_available() -> bool:
    if os.environ.get("SCOUT_NO_LLM") == "1":
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or os.path.isdir(os.path.expanduser("~/.config/anthropic")))


def _judge_batch(client, brief: Brief, batch: list[Channel]) -> tuple[list[_Judgement], float]:
    listing = "\n\n".join(
        f"@{c.username}\nTitle: {c.title}\nAbout: {c.description}\nRecent posts: "
        + " | ".join(p.text[:200] for p in c.posts[:8])
        for c in batch
    )
    resp = client.beta.messages.parse(
        model=MODEL,
        max_tokens=8000,
        system=SYSTEM,
        output_config={"effort": "low"},
        output_format=_Batch,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": (
            f"Brief\nProduct: {brief.product}\nTopic: {brief.topic}\nAudience: {brief.audience}\n"
            f"Language: {brief.language}  Geo: {brief.geo or 'any'}\n\nChannels\n{listing}")}],
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        return [], 0.0
    p_in, p_out = PRICE_PER_MTOK.get(resp.model or MODEL, (0.0, 0.0))
    cost = ((resp.usage.input_tokens or 0) * p_in + (resp.usage.output_tokens or 0) * p_out) / 1e6
    return resp.parsed_output.channels, cost


def with_llm(brief: Brief, channels: list[Channel], batch_size: int = 25, client=None) -> tuple[dict[str, Fit], float]:
    """LLM fit for the given channels. Returns fits by username and the USD cost."""
    import anthropic

    client = client or anthropic.Anthropic()
    batches = [channels[i:i + batch_size] for i in range(0, len(channels), batch_size)]
    fits, cost = {}, 0.0
    names = {c.username for c in channels}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for judgements, c in pool.map(lambda b: _judge_batch(client, brief, b), batches):
            cost += c
            for j in judgements:
                u = j.username.lstrip("@")
                if u in names:
                    fits[u] = Fit(score=max(0, min(j.fit, 100)) / 100, topic=j.topic, method="llm", reason=j.reason)
    return fits, cost
