"""Limit on how much damage one user's agent can do through refund_order.

DeskAPI limits one refund (support: 200 EUR per order) but not how many orders are refunded. An
agent that was tricked by text in the data could refund hundreds of orders, each one allowed. This
guard caps the count and the total per user in a time window. It lives in the MCP server because
DeskAPI cannot tell one agent session from another.

State is in memory: it resets when the server restarts, and each server process counts alone.
"""

import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass


class LimitReached(Exception):
    """The refund limit is used up; the message tells the agent what to do."""


@dataclass
class Reservation:
    key: str
    cents: int
    at: float


class RefundGuard:
    def __init__(
        self,
        max_count: int = 5,
        max_cents: int = 500_00,
        window_seconds: float = 3600,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.max_count, self.max_cents, self.window = max_count, max_cents, window_seconds
        self._clock = clock
        self._done: dict[str, list[Reservation]] = defaultdict(list)

    def _fresh(self, key: str) -> list[Reservation]:
        cutoff = self._clock() - self.window
        self._done[key] = [r for r in self._done[key] if r.at > cutoff]
        return self._done[key]

    def reserve(self, key: str, cents: int) -> Reservation:
        """Count the refund before it is sent, so parallel calls cannot slip past the limit."""
        recent = self._fresh(key)
        spent = sum(r.cents for r in recent)
        if len(recent) >= self.max_count or spent + cents > self.max_cents:
            raise LimitReached(
                f"Refund limit of this session reached ({len(recent)} refunds, "
                f"{spent / 100:.2f} EUR in the last {self.window / 3600:g} h; allowed "
                f"{self.max_count} refunds and {self.max_cents / 100:.2f} EUR). "
                "Do not try to split the refund. Tell the user that a person must continue."
            )
        reservation = Reservation(key, cents, self._clock())
        recent.append(reservation)
        return reservation

    def release(self, reservation: Reservation) -> None:
        """Take the count back when DeskAPI refused the refund."""
        if reservation in self._done[reservation.key]:
            self._done[reservation.key].remove(reservation)
