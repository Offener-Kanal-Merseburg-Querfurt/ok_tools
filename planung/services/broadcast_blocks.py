"""Broadcast blocks (Sendeblöcke) of a day: definitions and helpers.

A day has one or more blocks, e.g. a day block and an evening block. Each
block has a stable ``key`` (used in the id sent to the playout), a name and
a start and end on the clock; an end at or before the start is after
midnight. Without blocks configured in the planning settings, the day has
one block "Sendeblock" from the organization's broadcast start to end, as
before blocks existed.
"""

from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from datetime import time
from django.utils.text import slugify
from django.utils.translation import gettext as _
from typing import Any
from typing import Iterable


DAY_SECONDS = 24 * 3600
DEFAULT_BLOCK_KEY = "sendeblock"
DEFAULT_BLOCK_NAME = "Sendeblock"
# German weekday abbreviations for block names, independent of the locale.
WEEKDAYS_DE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


@dataclass(frozen=True)
class Block:
    """One block of the day; ``end`` is after ``start``, up to a day later."""

    key: str
    name: str
    start: int
    end: int

    @property
    def length(self) -> int:
        """Return the length in seconds."""
        return self.end - self.start

    def contains(self, seconds: int) -> bool:
        """Return whether a start at ``seconds`` after midnight lies in the block."""
        return self.start <= seconds < self.end

    def as_dict(self) -> dict[str, Any]:
        """Return the block for the planning calendar (JSON)."""
        return {
            "key": self.key,
            "name": self.name,
            "start": clock(self.start)[:5],
            "end": clock(self.end)[:5],
            "start_seconds": self.start,
            "end_seconds": self.end,
        }


def seconds_of(value: Any) -> int | None:
    """Return seconds after midnight for a time or 'HH:MM[:SS]', else None."""
    if isinstance(value, time):
        return value.hour * 3600 + value.minute * 60 + value.second
    parts = str(value or "").strip().split(":")
    if len(parts) not in (2, 3):
        return None
    try:
        numbers = [int(part) for part in parts]
    except ValueError:
        return None
    seconds = numbers[2] if len(numbers) == 3 else 0
    return numbers[0] * 3600 + numbers[1] * 60 + seconds


def clock(seconds: int) -> str:
    """Format seconds as HH:MM:SS on the clock, wrapping at midnight."""
    seconds = int(seconds) % DAY_SECONDS
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def make_block(key: str, name: str, start: Any, end: Any) -> Block:
    """Build a block from clock times; an end at or before the start is the next day."""
    start_sec = (seconds_of(start) or 0) % DAY_SECONDS
    end_sec = seconds_of(end)
    end_sec = start_sec if end_sec is None else end_sec % DAY_SECONDS
    if end_sec <= start_sec:
        end_sec += DAY_SECONDS
    return Block(key=key, name=name, start=start_sec, end=end_sec)


def overlapping_names(blocks: Iterable[Block]) -> list[tuple[str, str]]:
    """Return the pairs of block names whose windows overlap on the 24-hour clock."""
    blocks = list(blocks)
    pairs = []
    for index, first in enumerate(blocks):
        for second in blocks[index + 1:]:
            # Circular clock: shift the second block a day back and forth,
            # so a block past midnight meets an early morning one.
            for shift in (-DAY_SECONDS, 0, DAY_SECONDS):
                if first.start < second.end + shift and second.start + shift < first.end:
                    pairs.append((first.name, second.name))
                    break
    return pairs


def overlap_errors(blocks: Iterable[Block]) -> list[str]:
    """Return one message per pair of overlapping blocks."""
    return [
        _("Broadcast blocks %(first)s and %(second)s overlap.") % {"first": first, "second": second}
        for first, second in overlapping_names(blocks)
    ]


def unique_key(name: str, taken: Iterable[str]) -> str:
    """Return a slug for a new block that no other block uses."""
    taken = set(taken)
    base = slugify(name)[:40] or "block"
    key = base
    number = 2
    while key in taken:
        key = f"{base[:36]}-{number}"
        number += 1
    return key


def default_block() -> Block:
    """Return the one block used while none is configured (organization settings)."""
    from registration import organization_config

    return make_block(
        DEFAULT_BLOCK_KEY,
        DEFAULT_BLOCK_NAME,
        organization_config.get_broadcast_start(),
        organization_config.get_broadcast_end(),
    )


def get_blocks() -> list[Block]:
    """Return the day's blocks, sorted by start."""
    from planung.models import BroadcastBlock

    rows = list(BroadcastBlock.objects.all())
    if not rows:
        return [default_block()]
    blocks = [make_block(row.key, row.name, row.start, row.end) for row in rows]
    return sorted(blocks, key=lambda block: block.start)


def total_seconds(blocks: Iterable[Block]) -> int:
    """Return the broadcast time of all blocks of one day."""
    return sum(block.length for block in blocks)


def block_of(start: int, blocks: Iterable[Block], wrap: bool = False) -> Block | None:
    """Return the block a programme starting at ``start`` belongs to.

    ``start`` is seconds after midnight of the plan's day; a programme after
    midnight at the end of the plan has 24:00 added. With ``wrap`` a block
    running past midnight also takes early clock times (00:30 lies in
    22:00-02:00), for views that see clock times without the day.
    """
    blocks = list(blocks)
    for block in blocks:
        if block.contains(start):
            return block
    if wrap and start < DAY_SECONDS:
        for block in blocks:
            if block.contains(start + DAY_SECONDS):
                return block
    return None


def is_outside(start: int, blocks: Iterable[Block]) -> bool:
    """Return whether a clock time (seconds after midnight) lies in no block."""
    return block_of(start, blocks, wrap=True) is None


def seconds_in_blocks(start: int, end: int, blocks: Iterable[Block]) -> int:
    """Return how much of [start, end) lies inside the blocks."""
    total = 0
    for block in blocks:
        for shift in (0, DAY_SECONDS):
            overlap = min(end + shift, block.end) - max(start + shift, block.start)
            if overlap > 0:
                total += overlap
    return total


def day_name(name: str, plan_date: date) -> str:
    """Return a block's name for one day: name, German weekday and date.

    The playout treats blocks with the same name as reruns of each other,
    so the date makes every day's block distinct; the weekday is for people.
    A block past midnight carries the day of its plan.
    """
    return f"{name} {WEEKDAYS_DE[plan_date.weekday()]} {plan_date.strftime('%d.%m.%Y')}"


def week_preview(blocks: list[Block], colors: list[str], monday: date) -> dict[str, Any]:
    """Return how a week of blocks looks in the playout, for the settings page.

    One row per block in order of start, one column per weekday from
    ``monday``; each cell has the name sent to the playout and the colour
    of its weekday.
    """
    from datetime import timedelta

    dates = [monday + timedelta(days=offset) for offset in range(7)]
    days = [
        {"short": WEEKDAYS_DE[index], "date": day.strftime("%d.%m.%Y"), "color": colors[index]}
        for index, day in enumerate(dates)
    ]
    rows = [
        {
            "name": block.name,
            "time": f"{clock(block.start)[:5]}–{clock(block.end)[:5]}",
            "cells": [
                {"name": day_name(block.name, day), "color": colors[index]}
                for index, day in enumerate(dates)
            ],
        }
        for block in sorted(blocks, key=lambda block: block.start)
    ]
    return {"days": days, "rows": rows}

