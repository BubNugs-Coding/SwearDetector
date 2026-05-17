from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional


@dataclass
class DailyCount:
    day: date
    label: str
    count: int


def ensure_stats_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(json.dumps({"events": []}, indent=2), encoding="utf-8")


def _load_events(path: Path) -> list[dict]:
    ensure_stats_file(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    events = data.get("events", [])
    if not isinstance(events, list):
        return []
    return events


def _save_events(path: Path, events: list[dict]) -> None:
    ensure_stats_file(path)
    path.write_text(json.dumps({"events": events}, indent=2), encoding="utf-8")


def record_hit(path: Path, match: str, transcript: str) -> None:
    events = _load_events(path)
    events.append(
        {
            "ts": datetime.now().isoformat(timespec="seconds"),
            "match": match,
            "text": transcript,
        }
    )
    _save_events(path, events)


def count_today(path: Path) -> int:
    today = date.today().isoformat()
    return sum(1 for e in _load_events(path) if str(e.get("ts", "")).startswith(today))


def count_total(path: Path) -> int:
    return len(_load_events(path))


def daily_counts(path: Path, days: int = 14) -> list[DailyCount]:
    days = max(1, min(days, 90))
    end = date.today()
    start = end - timedelta(days=days - 1)

    counter: Counter[date] = Counter()
    for raw in _load_events(path):
        ts = str(raw.get("ts", ""))
        if len(ts) < 10:
            continue
        try:
            day = date.fromisoformat(ts[:10])
        except ValueError:
            continue
        if start <= day <= end:
            counter[day] += 1

    result: list[DailyCount] = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        result.append(
            DailyCount(
                day=day,
                label=day.strftime("%a %m/%d"),
                count=counter.get(day, 0),
            )
        )
    return result


def summary(path: Path, chart_days: int = 14) -> dict:
    daily = daily_counts(path, chart_days)
    week_total = sum(d.count for d in daily[-7:])
    return {
        "today": count_today(path),
        "total": count_total(path),
        "week": week_total,
        "daily": daily,
    }


def clear_stats(path: Path) -> None:
    _save_events(path, [])
