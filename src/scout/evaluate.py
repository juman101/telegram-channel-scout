"""Fraud-flag recall and precision on a labelled set of channels."""

from __future__ import annotations

from .config import Settings
from .fraud import assess
from .metrics import quality
from .models import Channel


def fraud_report(channels: list[Channel], labels: dict[str, str | None], s: Settings | None = None,
                 flag_at: tuple[str, ...] = ("high", "medium")) -> dict:
    s = s or Settings()
    tp = fp = fn = tn = 0
    by_kind: dict[str, list[int]] = {}
    missed, false_alarms = [], []
    for c in channels:
        f = assess(c, quality(c), s)
        flagged = f.risk in flag_at
        kind = labels.get(c.username)
        if kind:
            by_kind.setdefault(kind, [0, 0])
            by_kind[kind][1] += 1
            if flagged:
                tp += 1
                by_kind[kind][0] += 1
            else:
                fn += 1
                missed.append(c.username)
        elif flagged:
            fp += 1
            false_alarms.append((c.username, f.reasons))
        else:
            tn += 1
    return {
        "channels": len(channels),
        "fraudulent": tp + fn,
        "recall": round(tp / (tp + fn), 4) if tp + fn else None,
        "precision": round(tp / (tp + fp), 4) if tp + fp else None,
        "false_alarm_rate": round(fp / (fp + tn), 4) if fp + tn else None,
        "recall_by_kind": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_kind.items())},
        "missed": missed,
        "false_alarms": false_alarms,
    }
