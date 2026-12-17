"""Validation helpers for incoming planning payloads."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _
import re


TIME_RE = re.compile(r"^(?P<h>\d{2}):(?P<m>\d{2})(:(?P<s>\d{2}))?$")


class PlanningValidationError(Exception):
    """Structured validation error container."""

    def __init__(self, errors: list[dict], warnings: list[dict] | None = None):
        super().__init__("Invalid planning payload")
        self.errors = errors
        self.warnings = warnings or []


@dataclass(frozen=True)
class ValidatedPlanPayload:
    """Normalized, validated payload for save operations."""

    plan_date: date
    items: list[dict]
    draft: bool
    planned: bool
    comment: str
    warnings: list[dict]


def _time_to_seconds(value: str) -> int:
    """Convert HH:MM or HH:MM:SS into absolute seconds from 00:00:00."""
    match = TIME_RE.match(value or "")
    if not match:
        raise ValueError("invalid time format")
    h = int(match.group("h"))
    m = int(match.group("m"))
    s = int(match.group("s") or "0")
    if h > 23 or m > 59 or s > 59:
        raise ValueError("time out of range")
    return h * 3600 + m * 60 + s


def _seconds_to_label(seconds: int) -> str:
    """Render absolute seconds as HH:MM, wrapping past midnight."""
    seconds = int(seconds) % 86400
    return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}"


def _item_label(raw_item, idx: int) -> str:
    """Name a plan row for the operator: title and number, else its row."""
    raw_item = raw_item if isinstance(raw_item, dict) else {}
    title = str(raw_item.get("title") or "").strip()
    number = str(raw_item.get("number") or "").strip()
    if title and number:
        return _("%(title)s (No. %(number)s)") % {"title": title, "number": number}
    if title or number:
        return _("No. %(number)s") % {"number": number} if number else title
    return _("row %(row)s") % {"row": idx + 1}


def check_youth_protection(items: list[dict]) -> list[dict]:
    """Return errors for items scheduled outside their allowed window.

    The age rating comes from the licence; the window it may be aired in is
    configured per rating in the admin. Material that may not be shown during
    the day is rejected here rather than after it has gone out.
    """
    from licenses.models import License
    from licenses.models import YouthProtectionWindow

    windows = YouthProtectionWindow.enforced_windows()
    if not windows or not items:
        return []

    numbers = {item["number"] for item in items}
    categories = dict(
        License.objects.filter(number__in=numbers)
        .values_list("number", "youth_protection_category")
    )

    errors: list[dict] = []
    for idx, item in enumerate(items):
        window = windows.get(categories.get(item["number"]))
        if window is None:
            continue
        start_seconds = _time_to_seconds(item["start"])
        if window.allows(start_seconds, item["duration"]):
            continue
        end_label = _seconds_to_label(start_seconds + item["duration"])
        errors.append({
            "field": f"items[{idx}].start",
            "message": _(
                "%(title)s (%(number)s) is rated %(rating)s and may only be "
                "broadcast between %(from)s and %(to)s. Planned "
                "%(start)s-%(end)s."
            ) % {
                "title": item.get("title") or item["number"],
                "number": item["number"],
                "rating": window.get_category_display(),
                "from": window.start_time.strftime("%H:%M"),
                "to": window.end_time.strftime("%H:%M"),
                "start": _seconds_to_label(start_seconds),
                "end": end_label,
            },
            "youth_protection": {
                "category": window.category,
                "allowed_from": window.start_time.strftime("%H:%M"),
                "allowed_until": window.end_time.strftime("%H:%M"),
            },
        })
    return errors


def validate_day_plan_payload(data: dict) -> ValidatedPlanPayload:
    """Validate and normalize payload used by day-plan API."""
    errors: list[dict] = []
    warnings: list[dict] = []

    parsed_date = parse_date((data or {}).get("date") or "")
    if not parsed_date:
        errors.append({"field": "date", "message": _("Invalid date")})

    items = (data or {}).get("items", [])
    if not isinstance(items, list):
        errors.append({"field": "items", "message": _("Items must be a list")})
        items = []

    normalized_items: list[dict] = []
    seen_numbers: set[int] = set()
    schedule_slots: list[tuple[int, int, int, dict]] = []

    for idx, raw_item in enumerate(items):
        if not isinstance(raw_item, dict):
            errors.append({
                "field": f"items[{idx}]",
                "message": _("%(item)s: not a valid plan row.") % {"item": _item_label(None, idx)},
            })
            continue

        number = raw_item.get("number")
        start = (raw_item.get("start") or "").strip()
        duration = raw_item.get("duration")

        try:
            number_int = int(number)
        except Exception:
            errors.append({
                "field": f"items[{idx}].number",
                "message": _("%(item)s: the license number must be a whole number.") % {
                    "item": _item_label(raw_item, idx)},
            })
            continue

        try:
            duration_int = int(duration)
        except Exception:
            errors.append({
                "field": f"items[{idx}].duration",
                "message": _("%(item)s: the duration is missing or not a number of seconds.") % {
                    "item": _item_label(raw_item, idx)},
            })
            continue

        if duration_int <= 0:
            errors.append({
                "field": f"items[{idx}].duration",
                "message": _("%(item)s: the duration must be longer than zero.") % {
                    "item": _item_label(raw_item, idx)},
            })
            continue

        try:
            start_seconds = _time_to_seconds(start)
        except ValueError:
            errors.append({
                "field": f"items[{idx}].start",
                "message": _("%(item)s: the start time must be HH:MM or HH:MM:SS.") % {
                    "item": _item_label(raw_item, idx)},
            })
            continue

        if number_int in seen_numbers:
            warnings.append({
                "field": f"items[{idx}].number",
                "message": _("%(item)s is planned more than once on this day.") % {
                    "item": _item_label(raw_item, idx)},
            })
        seen_numbers.add(number_int)

        schedule_slots.append((idx, start_seconds, start_seconds + duration_int, raw_item))

        normalized = {
            **raw_item,
            "number": number_int,
            "start": start,
            "duration": duration_int,
        }
        # A start set by hand in the planning calendar; automatic placing
        # leaves it alone. Stored only when set, so older plans read as before.
        normalized.pop("manual_time", None)
        if raw_item.get("manual_time") is True:
            normalized["manual_time"] = True
        normalized_items.append(normalized)

    # Overlap detection: compare each row with the one reaching furthest so
    # far, so a long row that covers several later ones is found too.
    schedule_slots.sort(key=lambda x: x[1])
    furthest = None
    for slot in schedule_slots:
        cur_idx, cur_start, cur_end, cur_item = slot
        if furthest is not None and cur_start < furthest[2]:
            prev_idx, prev_start, prev_end, prev_item = furthest
            errors.append(
                {
                    "field": f"items[{cur_idx}].start",
                    "message": _(
                        "%(item)s, %(start)s-%(end)s, overlaps %(other)s, "
                        "%(other_start)s-%(other_end)s."
                    ) % {
                        "item": _item_label(cur_item, cur_idx),
                        "start": _seconds_to_label(cur_start),
                        "end": _seconds_to_label(cur_end),
                        "other": _item_label(prev_item, prev_idx),
                        "other_start": _seconds_to_label(prev_start),
                        "other_end": _seconds_to_label(prev_end),
                    },
                    "conflicts_with": prev_idx,
                }
            )
        if furthest is None or cur_end > furthest[2]:
            furthest = slot

    # Youth protection needs the licences, so it runs once the items are
    # normalized and only when the payload is otherwise sound.
    if not errors:
        errors.extend(check_youth_protection(normalized_items))

    if errors:
        raise PlanningValidationError(errors=errors, warnings=warnings)

    return ValidatedPlanPayload(
        plan_date=parsed_date,
        items=normalized_items,
        draft=bool((data or {}).get("draft", False)),
        planned=bool((data or {}).get("planned", False)),
        comment=((data or {}).get("comment") or ""),
        warnings=warnings,
    )
