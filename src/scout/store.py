"""Channel cache and job records. Postgres in Docker (DATABASE_URL), SQLite file by default."""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import JSON, Column, DateTime, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Session

from .models import Channel


class Base(DeclarativeBase):
    pass


class ChannelRow(Base):
    __tablename__ = "channels"
    username = Column(String(128), primary_key=True)
    source = Column(String(32))
    data = Column(JSON, nullable=False)
    fetched_at = Column(DateTime(timezone=True), nullable=False)


class JobRow(Base):
    __tablename__ = "jobs"
    id = Column(String(36), primary_key=True)
    status = Column(String(16), nullable=False)  # queued | running | done | error
    brief = Column(JSON, nullable=False)
    result = Column(JSON)
    error = Column(Text)
    created_at = Column(DateTime(timezone=True), nullable=False)
    finished_at = Column(DateTime(timezone=True))


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Store:
    def __init__(self, url: str | None = None):
        url = url or os.environ.get("DATABASE_URL", "sqlite:///scout.db")
        self.engine = create_engine(url, future=True)
        Base.metadata.create_all(self.engine)

    # channels ---------------------------------------------------------------------------
    def get_channel(self, username: str, ttl_hours: int) -> Channel | None:
        with Session(self.engine) as s:
            row = s.get(ChannelRow, username)
            if not row:
                return None
            fetched = row.fetched_at if row.fetched_at.tzinfo else row.fetched_at.replace(tzinfo=timezone.utc)
            if _now() - fetched > timedelta(hours=ttl_hours):
                return None
            return Channel.model_validate(row.data)

    def put_channel(self, ch: Channel) -> None:
        with Session(self.engine) as s:
            s.merge(ChannelRow(username=ch.username, source=ch.source,
                               data=json.loads(ch.model_dump_json()), fetched_at=_now()))
            s.commit()

    def channel_count(self) -> int:
        with Session(self.engine) as s:
            return len(s.scalars(select(ChannelRow.username)).all())

    # jobs -------------------------------------------------------------------------------
    def create_job(self, brief: dict) -> str:
        jid = str(uuid.uuid4())
        with Session(self.engine) as s:
            s.add(JobRow(id=jid, status="queued", brief=brief, created_at=_now()))
            s.commit()
        return jid

    def update_job(self, jid: str, **fields) -> None:
        with Session(self.engine) as s:
            row = s.get(JobRow, jid)
            for k, v in fields.items():
                setattr(row, k, v)
            if fields.get("status") in ("done", "error"):
                row.finished_at = _now()
            s.commit()

    def get_job(self, jid: str) -> dict | None:
        with Session(self.engine) as s:
            row = s.get(JobRow, jid)
            if not row:
                return None
            return {"id": row.id, "status": row.status, "brief": row.brief, "result": row.result, "error": row.error,
                    "created_at": row.created_at.isoformat(), "finished_at": row.finished_at.isoformat() if row.finished_at else None}
