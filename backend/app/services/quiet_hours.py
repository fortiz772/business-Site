"""Quiet-hours evaluation (Section 5).

Quiet hours may wrap midnight (default 21:00-08:00), so this is interval
arithmetic in the user's local timezone, not a naive UTC comparison.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo


@dataclass
class QuietHoursWindow:
    start: time
    end: time
    tz: ZoneInfo

    @classmethod
    def from_strings(cls, start_hhmm: str, end_hhmm: str, timezone: str) -> "QuietHoursWindow":
        sh, sm = (int(x) for x in start_hhmm.split(":"))
        eh, em = (int(x) for x in end_hhmm.split(":"))
        return cls(start=time(sh, sm), end=time(eh, em), tz=ZoneInfo(timezone))

    @staticmethod
    def _as_aware_utc(moment_utc: datetime) -> datetime:
        # datetime.utcnow() (used throughout this app) returns a naive
        # datetime that is already in UTC — .astimezone() on a naive value
        # would instead assume the *host's local* timezone, which is wrong
        # here regardless of what the host happens to be set to.
        if moment_utc.tzinfo is None:
            return moment_utc.replace(tzinfo=ZoneInfo("UTC"))
        return moment_utc.astimezone(ZoneInfo("UTC"))

    def is_quiet_at(self, moment_utc: datetime) -> bool:
        local = self._as_aware_utc(moment_utc).astimezone(self.tz)
        local_t = local.time()
        if self.start <= self.end:
            return self.start <= local_t < self.end
        # wraps midnight, e.g. 21:00 -> 08:00
        return local_t >= self.start or local_t < self.end

    def next_end_at_or_after(self, moment_utc: datetime) -> datetime:
        """The next local `end` time at/after `moment_utc`, returned as a
        naive UTC datetime (matching the naive-UTC convention the rest of
        this codebase uses for all DateTime columns)."""
        local = self._as_aware_utc(moment_utc).astimezone(self.tz)
        candidate = local.replace(hour=self.end.hour, minute=self.end.minute, second=0, microsecond=0)
        if candidate < local:
            candidate += timedelta(days=1)
        return candidate.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
