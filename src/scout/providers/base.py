"""What a data source must provide. Scout only uses official APIs or data you own."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import Brief, Channel


class Provider(ABC):
    name = "base"

    @abstractmethod
    def search(self, brief: Brief, limit: int = 300) -> list[str]:
        """Candidate channel usernames for a brief (keyword / category search)."""

    def similar(self, username: str, limit: int = 20) -> list[str]:
        """Channels similar to this one. Optional."""
        return []

    @abstractmethod
    def fetch(self, username: str) -> Channel | None:
        """Full channel data: metadata, recent posts, subscriber history, price if known."""
