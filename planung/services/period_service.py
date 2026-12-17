"""Check, send and export the day plans of a period (several days at once).

Each day goes through exactly the services of the day plan's buttons
(``send_playout_import``, ``send_playout_schedule``); this module only
decides which days to touch and collects the results. Days without plan or
with an empty plan are skipped: sending an empty day would delete its blocks
in the playout.
"""

from __future__ import annotations
from datetime import date
from datetime import timedelta
from django.utils.translation import gettext as _
from planung.models import TagesPlan
from planung.services import playout_import_service
from planung.services.plan_service import enrich_plan_items
from typing import Any
import logging


logger = logging.getLogger(__name__)

MAX_PERIOD_DAYS = 62
ACTION_METADATA = "metadata"
ACTION_SCHEDULE = "schedule"
SEND_ACTIONS = (ACTION_METADATA, ACTION_SCHEDULE)

STATUS_OK = "ok"
STATUS_SKIPPED = "skipped"
STATUS_OVERLAP = "overlap"
STATUS_SENT = "sent"
STATUS_FAILED = "failed"

WEEKDAYS_DE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


class PeriodError(ValueError):
    """The period asked for cannot be used (bad dates, too long)."""


def parse_period(start: date | None, end: date | None) -> list[date]:
    """Return the days from start to end (both included), at most MAX_PERIOD_DAYS."""
    if not start or not end:
        raise PeriodError(_("Enter a start and an end date."))
    if end < start:
        raise PeriodError(_("The end is before the start."))
    days = (end - start).days + 1
    if days > MAX_PERIOD_DAYS:
        raise PeriodError(_("At most %(days)s days at once.") % {"days": MAX_PERIOD_DAYS})
    return [start + timedelta(days=offset) for offset in range(days)]


def _day_label(day: date) -> str:
    return f"{WEEKDAYS_DE[day.weekday()]} {day:%d.%m.%Y}"


def _plans(days: list[date]) -> dict[date, TagesPlan]:
    return {plan.datum: plan for plan in TagesPlan.objects.filter(datum__in=days)}


def _items(plan: TagesPlan | None) -> list[dict[str, Any]]:
    if plan is None:
        return []
    return list((plan.json_plan or {}).get("items") or [])


def _skip_reason(plan: TagesPlan | None) -> str:
    return _("no plan, skipped") if plan is None else _("empty plan, skipped")


def check_day(day: date, plan: TagesPlan | None) -> dict[str, Any]:
    """Describe what sending the day would do, without sending anything."""
    items = _items(plan)
    result: dict[str, Any] = {
        "date": day.isoformat(),
        "label": _day_label(day),
        "items": len(items),
        "blocks": [],
        "status": STATUS_OK,
        "status_label": _("ready"),
        "messages": [],
        "duration_changes": [],
        "planned": bool(plan and (plan.json_plan or {}).get("planned")),
    }
    if not items:
        result["status"] = STATUS_SKIPPED
        result["status_label"] = _skip_reason(plan)
        return result

    json_plan = plan.json_plan or {}
    schedule = playout_import_service.build_playout_schedule(
        day, items, json_plan.get("draft", False), json_plan.get("planned", False),
    )
    result["blocks"] = [
        {"name": block["name"], "items": len(block.get("items") or [])}
        for block in schedule.payload.get("blocks") or []
    ]
    outside = len(schedule.payload.get("items") or [])
    if outside:
        result["blocks"].append({"name": _("outside the blocks"), "items": outside})
    result["messages"] = [
        f"{issue.get('title') or issue.get('media_id')}: {issue.get('detail') or issue.get('reason_label')}"
        for issue in schedule.issues
    ]
    for item in enrich_plan_items(items):
        change = item.get("duration_changed")
        if change:
            result["duration_changes"].append(
                _("%(title)s: duration changed %(saved)s → %(actual)s (new file %(file)s)") % {
                    "title": item.get("title") or item.get("number"),
                    "saved": playout_import_service._duration_text(change["saved"]),
                    "actual": playout_import_service._duration_text(change["actual"]),
                    "file": change["filename"],
                }
            )
    if schedule.overlaps:
        result["status"] = STATUS_OVERLAP
        result["status_label"] = _("overlap, the schedule is not sent")
        result["messages"] = schedule.overlaps + result["messages"]
    return result


def check_period(days: list[date]) -> list[dict[str, Any]]:
    """Return the dry run of every day of the period."""
    plans = _plans(days)
    return [check_day(day, plans.get(day)) for day in days]


def import_result_dict(result: playout_import_service.PlayoutImportResult) -> dict[str, Any]:
    """Return the metadata result as the day plan's button gets it."""
    return {
        "configured": result.configured,
        "sent": result.sent,
        "matched": result.matched,
        "unmatched": result.unmatched,
        "error": result.error,
    }


def schedule_result_dict(result: playout_import_service.PlayoutScheduleResult) -> dict[str, Any]:
    """Return the schedule result as the day plan's button gets it."""
    return {
        "configured": result.configured,
        "sent": result.sent,
        "created": result.created,
        "placeholders_created": result.placeholders_created,
        "rejected": result.rejected,
        "issues": result.issues,
        "blocks": result.blocks,
        "overlaps": result.overlaps,
        "error": result.error,
    }


def send_day(day: date, actions: list[str], plan: TagesPlan | None = None) -> dict[str, Any]:
    """Send one day of a period with the day plan's own services.

    An empty or missing day is skipped. A failure (also an exception) is
    reported for the day and never raised, so the next days still go out.
    """
    if plan is None:
        plan = TagesPlan.objects.filter(datum=day).first()
    items = _items(plan)
    result: dict[str, Any] = {
        "date": day.isoformat(),
        "label": _day_label(day),
        "status": STATUS_SENT,
        "metadata": None,
        "schedule": None,
    }
    if not items:
        result["status"] = STATUS_SKIPPED
        result["status_label"] = _skip_reason(plan)
        return result

    json_plan = plan.json_plan or {}
    failed = False
    if ACTION_METADATA in actions:
        try:
            metadata = import_result_dict(playout_import_service.send_playout_import(items))
        except Exception as exc:  # one day must not stop the period
            logger.exception("Period send: metadata of %s failed", day)
            metadata = {"error": str(exc)}
        result["metadata"] = metadata
        failed = failed or bool(metadata.get("error"))
    if ACTION_SCHEDULE in actions:
        try:
            schedule = schedule_result_dict(playout_import_service.send_playout_schedule(
                plan_date=day,
                plan_items=items,
                draft=json_plan.get("draft", False),
                planned=json_plan.get("planned", False),
            ))
        except Exception as exc:  # one day must not stop the period
            logger.exception("Period send: schedule of %s failed", day)
            schedule = {"error": str(exc)}
        result["schedule"] = schedule
        failed = failed or bool(schedule.get("error"))
    if failed:
        result["status"] = STATUS_FAILED
    result["status_label"] = _("failed") if failed else _("sent")
    return result


def send_period(days: list[date], actions: list[str]) -> list[dict[str, Any]]:
    """Send every day of a period one after the other (see send_day)."""
    plans = _plans(days)
    return [send_day(day, actions, plans.get(day)) for day in days]


def day_export(plan: TagesPlan) -> dict[str, Any]:
    """Return one day as the day plan's JSON export has it."""
    return {
        "date": str(plan.datum),
        "comment": plan.kommentar or "",
        "plan": plan.json_plan,
    }


def export_period(days: list[date]) -> dict[str, Any]:
    """Return the JSON export of a period: every day that has a plan, in order."""
    plans = _plans(days)
    return {
        "from": days[0].isoformat(),
        "to": days[-1].isoformat(),
        "days": [day_export(plans[day]) for day in days if day in plans],
    }
