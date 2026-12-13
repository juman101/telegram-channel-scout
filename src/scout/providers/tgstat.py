"""TGStat API provider (https://api.tgstat.ru, paid token required).

Endpoint names and fields follow TGStat's public API documentation. They have NOT been run
against the live API in this repository (no token was available while building it), so check
the field names against your plan's responses before relying on this. Set TGSTAT_TOKEN.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timezone

import httpx

from ..models import Brief, Channel, Post, SubscriberPoint
from .base import Provider

BASE = "https://api.tgstat.ru"


class TGStatError(RuntimeError):
    pass


class TGStatProvider(Provider):
    name = "tgstat"

    def __init__(self, token: str | None = None, client: httpx.Client | None = None):
        self.token = token or os.environ.get("TGSTAT_TOKEN")
        if not self.token:
            raise TGStatError("Set TGSTAT_TOKEN to use the TGStat provider.")
        self.http = client or httpx.Client(base_url=BASE, timeout=30)

    def _get(self, path: str, **params) -> dict:
        r = self.http.get(path, params={"token": self.token, **{k: v for k, v in params.items() if v is not None}})
        r.raise_for_status()
        data = r.json()
        if data.get("status") != "ok":
            raise TGStatError(f"{path}: {data.get('error', 'unknown error')}")
        return data["response"]

    def search(self, brief: Brief, limit: int = 300) -> list[str]:
        found: list[str] = []
        queries = [brief.topic, *brief.keywords] or [brief.product]
        for q in queries:
            resp = self._get("/channels/search", q=q, peer_type="channel", language=brief.language,
                             country=(brief.geo or "").lower() or None, limit=100)
            for item in resp.get("items", []):
                u = (item.get("username") or "").lstrip("@")
                if u and u not in found:
                    found.append(u)
            if len(found) >= limit:
                break
        return found[:limit]

    def similar(self, username: str, limit: int = 20) -> list[str]:
        # Mentions are the documented way to find related channels: who mentions this one.
        resp = self._get("/channels/mentions", channelId=f"@{username}", limit=limit)
        out = []
        for item in resp.get("items", []):
            ch = item.get("channel") or {}
            u = (ch.get("username") or "").lstrip("@")
            if u:
                out.append(u)
        return out

    def fetch(self, username: str) -> Channel | None:
        cid = f"@{username}"
        info = self._get("/channels/get", channelId=cid)
        posts = self._get("/channels/posts", channelId=cid, limit=50, extended=0).get("items", [])
        subs = self._get("/channels/subscribers", channelId=cid, group="day").get("items", [])
        mentions = self._get("/channels/mentions", channelId=cid, limit=100).get("items", [])
        return Channel(
            username=username,
            title=info.get("title", username),
            description=info.get("about") or "",
            language=info.get("language"),
            country=info.get("country"),
            category=info.get("category"),
            subscribers=int(info.get("participants_count") or 0),
            posts=[
                Post(
                    id=int(p.get("id", i)),
                    date=datetime.fromtimestamp(int(p.get("date", 0)), tz=timezone.utc),
                    text=p.get("text") or "",
                    views=p.get("views"),
                    forwards=p.get("forwards_count"),
                    forwarded_from=(p.get("forwarded_from") or None),
                )
                for i, p in enumerate(posts)
            ],
            subscriber_history=[
                SubscriberPoint(day=date.fromisoformat(str(s["period"])[:10]), subscribers=int(s["participants_count"]))
                for s in subs if s.get("period")
            ],
            inbound_mentions=[
                SubscriberPoint(day=datetime.fromtimestamp(int(m["mentionDate"]), tz=timezone.utc).date(), subscribers=0)
                for m in mentions if m.get("mentionDate")
            ],
            source="tgstat",
            fetched_at=datetime.now(timezone.utc),
        )
