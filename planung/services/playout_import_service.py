"""Send planned media metadata and schedule to an external playout system."""

from __future__ import annotations
from dataclasses import dataclass
from dataclasses import field
from datetime import date
from django.apps import apps
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from licenses.models import License
from licenses.models import YouthProtectionCategory
from planung.models import PlanungConfig
from planung.serializers import _sender_name
from planung.services import broadcast_blocks
from requests import RequestException
from typing import Any
import logging
import requests


logger = logging.getLogger(__name__)


YOUTH_PROTECTION_MAP = {
    YouthProtectionCategory.NONE: "0+",
    YouthProtectionCategory.FROM_12: "12",
    YouthProtectionCategory.FROM_16: "16",
    YouthProtectionCategory.FROM_18: "18",
}


@dataclass(frozen=True)
class PlayoutImportResult:
    configured: bool
    sent: int
    matched: int | None
    unmatched: list[str]
    error: str


@dataclass(frozen=True)
class PlayoutMissingMediaResult:
    configured: bool
    items: list[dict[str, Any]]
    total: int
    page: int
    page_size: int
    error: str


@dataclass(frozen=True)
class PlayoutScheduleResult:
    """Outcome of sending a day's schedule to the playout."""

    configured: bool
    sent: int
    created: int | None
    error: str
    placeholders_created: int | None = None
    rejected: int | None = None
    # Rows the playout did not take, each with position, reason, reason_label,
    # detail and what we sent for that position (title, media_id, start).
    issues: list[dict[str, Any]] = field(default_factory=list)
    # One entry per block: external_id, block_id, action, action_label,
    # start_datetime, end_datetime.
    blocks: list[dict[str, Any]] = field(default_factory=list)


# One block per broadcast block of the day (planning settings). The id has to
# stay the same for a day and block, so sending the day again replaces the
# block instead of adding a second one; the name carries the date, because
# the playout treats blocks with the same name as reruns of each other.
SCHEDULE_BLOCK_ID_PREFIX = "oktools-plan-"

ISSUE_REASON_LABELS = {
    "overlap": _("overlaps another programme in the playout"),
    "age_rating_violation": _("youth protection does not allow this time"),
    "missing_start": _("start time is missing"),
    "invalid_duration": _("duration is missing or zero"),
    "unsupported_kind": _("unknown programme type"),
    "missing_filename": _("video without file name"),
    "unmatched": _("not found in the playout"),
    "rejected": _("rejected by the playout"),
    "live_source_not_found": _("live source not found in the playout"),
}

BLOCK_ACTION_LABELS = {
    "created": _("block created"),
    "updated": _("block updated"),
    "deleted": _("block deleted"),
    "not_found": _("no block to delete"),
    "rejected": _("block not taken, it stays as it was"),
}


def _duration_seconds(video_file: Any, license_obj: License) -> float | None:
    """Return the best known duration in seconds."""
    video_duration = getattr(video_file, "duration", None)
    if video_duration:
        return video_duration.total_seconds()
    license_duration = getattr(license_obj, "duration", None)
    if license_duration:
        return license_duration.total_seconds()
    return None


def _resolution(video_file: Any) -> str:
    """Return video resolution as WIDTHxHEIGHT when available."""
    width = getattr(video_file, "width", None)
    height = getattr(video_file, "height", None)
    if width and height:
        return f"{width}x{height}"
    return ""


def _author_name(license_obj: License) -> str:
    """Build an author name from the license profile."""
    profile = getattr(license_obj, "profile", None)
    if not profile:
        return ""
    first_name = getattr(profile, "first_name", "") or ""
    last_name = getattr(profile, "last_name", "") or ""
    return f"{first_name} {last_name}".strip()


def _language_code() -> str:
    """Return the configured base language code for outbound metadata."""
    from django.conf import settings

    language = getattr(settings, "LANGUAGE_CODE", "") or ""
    return language.lower().split("-")[0]


def _production_year(license_obj: License) -> int | None:
    """Return the closest available year for playout metadata."""
    suggested_date = getattr(license_obj, "suggested_date", None)
    if suggested_date:
        return suggested_date.year
    created_at = getattr(license_obj, "created_at", None)
    if created_at:
        return created_at.year
    return None


def _tags(license_obj: License) -> list[str]:
    """Return cleaned license tags, capped to the public metadata limit."""
    tags = getattr(license_obj, "tags", None)
    if not isinstance(tags, list):
        return []
    return [str(tag).strip() for tag in tags if str(tag).strip()][:4]


def _build_item(license_obj: License, video_file: Any) -> dict[str, Any] | None:
    """Build one external playout payload item for a license."""
    filename = getattr(video_file, "filename", "")
    if not video_file or not filename:
        return None

    category = getattr(license_obj, "category", None)

    item: dict[str, Any] = {
        "media_id": str(license_obj.number),
        "filename": filename,
        "title": getattr(license_obj, "title", "") or "",
        "description": getattr(license_obj, "description", "") or "",
        "author": _author_name(license_obj),
        "sender": _sender_name(license_obj),
        "language": _language_code(),
        "category_name": getattr(category, "name", "") if category else "",
        "tags": _tags(license_obj),
        "filler_category": "none",
    }

    production_year = _production_year(license_obj)
    if production_year is not None:
        item["production_year"] = production_year
    duration_sec = _duration_seconds(video_file, license_obj)
    if duration_sec is not None:
        item["duration_sec"] = duration_sec
    video_codec = getattr(video_file, "video_codec", "")
    if video_codec:
        item["video_codec"] = video_codec
    audio_codec = getattr(video_file, "audio_codec", "")
    if audio_codec:
        item["audio_codec"] = audio_codec
    fps = getattr(video_file, "fps", None)
    if fps is not None:
        item["fps"] = fps
    resolution = _resolution(video_file)
    if resolution:
        item["resolution"] = resolution

    return item


def build_playout_import_items(plan_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build outbound playout metadata items from day-plan rows."""
    license_numbers = [item.get("number") for item in plan_items if item.get("number")]
    if not license_numbers:
        return []

    licenses = License.objects.filter(number__in=license_numbers).select_related(
        "category",
        "profile__media_authority",
    )
    licenses_by_number = {license_obj.number: license_obj for license_obj in licenses}

    video_files_by_number: dict[int, Any] = {}
    try:
        VideoFile = apps.get_model("media_files", "VideoFile")
        video_files = VideoFile.objects.filter(
            number__in=license_numbers, is_preview=False,
        ).select_related("storage_location")
        for video_file in video_files:
            existing = video_files_by_number.get(video_file.number)
            if existing and existing.is_manual_primary:
                continue
            if not existing or video_file.is_manual_primary:
                video_files_by_number[video_file.number] = video_file
    except (ImportError, LookupError):
        video_files_by_number = {}

    payload_items = []
    for plan_item in plan_items:
        license_obj = licenses_by_number.get(plan_item.get("number"))
        if not license_obj:
            continue
        payload_item = _build_item(license_obj, video_files_by_number.get(license_obj.number))
        if payload_item:
            payload_items.append(payload_item)
    return payload_items


def send_playout_import(plan_items: list[dict[str, Any]]) -> PlayoutImportResult:
    """Send planned media metadata to the configured playout import endpoint."""
    config = PlanungConfig.get_config()
    if not config.is_playout_import_configured():
        return PlayoutImportResult(
            configured=False,
            sent=0,
            matched=None,
            unmatched=[],
            error="",
        )

    url = config.playout_import_url
    api_key = config.playout_import_api_key
    timeout = config.playout_import_timeout
    payload_items = build_playout_import_items(plan_items)
    if not payload_items:
        return PlayoutImportResult(
            configured=True,
            sent=0,
            matched=0,
            unmatched=[],
            error="",
        )

    try:
        response = requests.post(
            url,
            json={"items": payload_items},
            headers={"Content-Type": "application/json", "X-API-Key": api_key},
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
    except (RequestException, ValueError) as exc:
        logger.exception("Failed to send playout media metadata")
        return PlayoutImportResult(
            configured=True,
            sent=len(payload_items),
            matched=None,
            unmatched=[],
            error=str(exc),
        )

    unmatched = data.get("unmatched", [])
    if not isinstance(unmatched, list):
        unmatched = []

    return PlayoutImportResult(
        configured=True,
        sent=len(payload_items),
        matched=data.get("matched"),
        unmatched=unmatched,
        error="",
    )


def fetch_playout_missing_media(*, page: int = 1, page_size: int | None = None) -> PlayoutMissingMediaResult:
    """Fetch playout files that exist there but do not yet have metadata."""
    config = PlanungConfig.get_config()
    effective_page_size = page_size or config.playout_missing_page_size
    if not config.is_playout_missing_configured():
        return PlayoutMissingMediaResult(
            configured=False,
            items=[],
            total=0,
            page=page,
            page_size=effective_page_size,
            error="",
        )

    try:
        response = requests.get(
            config.get_playout_missing_url(),
            params={"page": page, "page_size": effective_page_size},
            headers={"X-API-Key": config.playout_import_api_key},
            timeout=config.playout_import_timeout,
        )
        response.raise_for_status()
        data = response.json()
    except (RequestException, ValueError) as exc:
        logger.exception("Failed to fetch playout files missing metadata")
        return PlayoutMissingMediaResult(
            configured=True,
            items=[],
            total=0,
            page=page,
            page_size=effective_page_size,
            error=str(exc),
        )

    items = data.get("items", [])
    if not isinstance(items, list):
        items = []

    return PlayoutMissingMediaResult(
        configured=True,
        items=items,
        total=int(data.get("total") or 0),
        page=int(data.get("page") or page),
        page_size=int(data.get("page_size") or effective_page_size),
        error="",
    )


def _youth_protection_label(license_obj: License) -> str:
    ypc = getattr(license_obj, "youth_protection_category", None) or ""
    return YOUTH_PROTECTION_MAP.get(ypc, "0+")


def _start_time(value: Any) -> str:
    """Return local schedule time as HH:MM:SS."""
    if hasattr(value, "strftime"):
        return value.strftime("%H:%M:%S")
    text = str(value or "").strip()
    if not text:
        return ""
    parts = text.split(":")
    if len(parts) == 2:
        return f"{parts[0].zfill(2)}:{parts[1].zfill(2)}:00"
    if len(parts) == 3:
        return f"{parts[0].zfill(2)}:{parts[1].zfill(2)}:{parts[2].zfill(2)}"
    return text


def _duration_sec(value: Any) -> int:
    """Return schedule duration as integer seconds."""
    if isinstance(value, (int, float)):
        return int(value)
    if hasattr(value, "total_seconds"):
        return int(value.total_seconds())
    text = str(value or "").strip()
    if not text:
        return 0
    parts = text.split(":")
    try:
        if len(parts) == 3:
            hours, minutes, seconds = [int(part) for part in parts]
            return hours * 3600 + minutes * 60 + seconds
        if len(parts) == 2:
            minutes, seconds = [int(part) for part in parts]
            return minutes * 60 + seconds
        return int(float(text))
    except (TypeError, ValueError):
        return 0


def _determine_kind(license_obj: License, has_video_file: bool, explicit_kind: Any = "") -> str:
    explicit = str(explicit_kind or "").strip().lower()
    if explicit in {"placeholder", "freistellung"}:
        return "placeholder"
    if getattr(license_obj, "is_live", False):
        return "live"
    if explicit == "live":
        return "live"
    if has_video_file:
        return "video"
    return "placeholder"


def _first_text(*values: Any) -> str:
    """Return the first non-empty text value."""
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _add_plan_item_metadata(item: dict[str, Any], plan_item: dict[str, Any]) -> None:
    """Copy optional placeholder metadata from a stored plan row."""
    for source_key, target_key in (
        ("description", "description"),
        ("author", "author"),
        ("sender_responsible", "author"),
        ("category", "category"),
        ("category_name", "category"),
    ):
        if target_key in item:
            continue
        value = _first_text(plan_item.get(source_key))
        if value:
            item[target_key] = value

    language = _first_text(plan_item.get("language"))
    item["language"] = language or _language_code()

    youth_protection = _first_text(
        plan_item.get("youth_protection"),
        plan_item.get("age_rating"),
    )
    if youth_protection:
        item["youth_protection"] = youth_protection


def _placeholder_filename(plan_item: dict[str, Any]) -> str:
    """Return the expected placeholder file name from a plan row."""
    return _first_text(plan_item.get("placeholder_filename"), plan_item.get("filename"))


def build_playout_schedule_items(plan_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build the playout schedule rows of a day plan, one per plan row."""
    license_numbers = [item.get("number") for item in plan_items if item.get("number")]
    licenses_by_number: dict[int, License] = {}
    video_files_by_number: dict[int, Any] = {}

    if license_numbers:
        licenses = License.objects.filter(number__in=license_numbers).select_related(
            "category", "profile__media_authority",
        )
        licenses_by_number = {lic.number: lic for lic in licenses}
        try:
            VideoFile = apps.get_model("media_files", "VideoFile")
            video_files = VideoFile.objects.filter(
                number__in=license_numbers, is_preview=False,
            ).select_related("storage_location")
            for vf in video_files:
                existing = video_files_by_number.get(vf.number)
                if existing and existing.is_manual_primary:
                    continue
                if not existing or vf.is_manual_primary:
                    video_files_by_number[vf.number] = vf
        except (ImportError, LookupError):
            pass

    schedule_items: list[dict[str, Any]] = []
    for position, plan_item in enumerate(plan_items, start=1):
        number = plan_item.get("number")
        license_obj = licenses_by_number.get(number) if number else None
        video_file = video_files_by_number.get(number) if number else None

        if not license_obj:
            item = {
                "position": position,
                "start": _start_time(plan_item.get("start", "")),
                "duration_sec": _duration_sec(plan_item.get("duration", 0)),
                "kind": "placeholder",
                "title": plan_item.get("title", ""),
                "youth_protection": "0+",
            }
            if number:
                item["media_id"] = str(number)
            filename = _placeholder_filename(plan_item)
            if filename:
                item["placeholder_filename"] = filename
            _add_plan_item_metadata(item, plan_item)
            schedule_items.append(item)
            continue

        kind = _determine_kind(license_obj, video_file is not None, plan_item.get("kind", ""))
        item: dict[str, Any] = {
            "position": position,
            "start": _start_time(plan_item.get("start", "")),
            "duration_sec": _duration_sec(plan_item.get("duration", 0)),
            "kind": kind,
            "media_id": str(license_obj.number),
            "title": getattr(license_obj, "title", "") or "",
            "youth_protection": _youth_protection_label(license_obj),
        }

        category = getattr(license_obj, "category", None)
        if category:
            item["category"] = str(getattr(category, "name", "") or "")

        if kind == "video" and video_file:
            item["filename"] = getattr(video_file, "filename", "")
        elif kind == "placeholder":
            placeholder_filename = _placeholder_filename(plan_item)
            if placeholder_filename:
                item["placeholder_filename"] = placeholder_filename
            is_screen_board = getattr(license_obj, "is_screen_board", False)
            if is_screen_board and "placeholder_filename" not in item:
                item["placeholder_filename"] = f"{number}_freistellung.mp4"

        if kind == "live":
            item["live_source_name"] = getattr(license_obj, "title", "") or ""

        subtitle = getattr(license_obj, "subtitle", "") or ""
        if subtitle:
            item["subtitle"] = subtitle

        description = getattr(license_obj, "description", "") or ""
        if description:
            item["description"] = description

        author = _author_name(license_obj)
        if author:
            item["author"] = author

        sender = _sender_name(license_obj)
        if sender:
            item["sender"] = sender

        tags = _tags(license_obj)
        if tags:
            item["tags"] = tags

        is_live = getattr(license_obj, "is_live", False)
        if is_live:
            item["is_live"] = True

        repetitions_allowed = getattr(license_obj, "repetitions_allowed", None)
        if repetitions_allowed is not None:
            item["repetitions_allowed"] = repetitions_allowed

        production_year = _production_year(license_obj)
        if production_year is not None:
            item["production_year"] = production_year

        item["language"] = _language_code()

        if video_file:
            duration_sec = _duration_seconds(video_file, license_obj)
            if duration_sec is not None:
                item["duration_sec"] = int(duration_sec)

            video_codec = getattr(video_file, "video_codec", "")
            if video_codec:
                item["video_codec"] = video_codec
            audio_codec = getattr(video_file, "audio_codec", "")
            if audio_codec:
                item["audio_codec"] = audio_codec
            fps = getattr(video_file, "fps", None)
            if fps is not None:
                item["fps"] = fps
            resolution = _resolution(video_file)
            if resolution:
                item["resolution"] = resolution

        schedule_items.append(item)

    return schedule_items


@dataclass(frozen=True)
class PlayoutSchedule:
    """The payload for the playout and the rows that could not go into it."""

    payload: dict[str, Any]
    # Same shape as the playout's issues (position, reason, title, ...).
    issues: list[dict[str, Any]] = field(default_factory=list)


def _local_issue(row: dict[str, Any], reason: str, detail: str) -> dict[str, Any]:
    """Describe a row OK-Tools did not send, like an issue from the playout."""
    return {
        "position": row.get("position"),
        "reason": reason,
        "reason_label": _label(ISSUE_REASON_LABELS, reason),
        "detail": detail,
        "filename": str(row.get("filename") or ""),
        "title": str(row.get("title") or ""),
        "media_id": str(row.get("media_id") or ""),
        "start": "",
    }


def _block_payload(
    plan_date: date, block: broadcast_blocks.Block, rows: list[dict[str, Any]], color: str,
) -> dict[str, Any]:
    """Return one block of the day exactly as it is set in OK-Tools.

    The name carries weekday and date; the colour is the one of the plan
    day's weekday from the planning settings.
    """
    payload: dict[str, Any] = {
        "external_id": f"{SCHEDULE_BLOCK_ID_PREFIX}{plan_date.isoformat()}-{block.key}",
        "name": broadcast_blocks.day_name(block.name, plan_date),
        "start": broadcast_blocks.clock(block.start),
    }
    if color:
        payload["color"] = color
    if block.length >= broadcast_blocks.DAY_SECONDS:
        # A block of a whole day: its end on the clock would equal its start.
        payload["planned_duration_sec"] = block.length
    else:
        payload["end"] = broadcast_blocks.clock(block.end)
    payload["items"] = rows
    return payload


def build_playout_schedule(
    plan_date: date,
    plan_items: list[dict[str, Any]],
    draft: bool,
    planned: bool,
    blocks: list[broadcast_blocks.Block] | None = None,
    color: str | None = None,
) -> PlayoutSchedule:
    """Build the outbound playout schedule of a day plan.

    Every broadcast block of the day is one block with exactly its window from
    the planning settings, also when no programme is in it: an empty block
    removes the one sent earlier. A programme belongs to the block its start
    lies in and may run past the block's end. Programmes that start outside
    every block go into the flat ``items`` list, as before blocks existed;
    one of them without a start cannot be sent and becomes an issue. A row
    without start inside a block follows the previous row there.

    Plan rows are in broadcast order and the planner wraps at 24:00, so a
    clock time that jumps back by more than half a day is after midnight.
    Every block gets the colour of the plan day's weekday (also the part
    after midnight belongs to the plan day).
    """
    if blocks is None:
        blocks = broadcast_blocks.get_blocks()
    if color is None:
        color = PlanungConfig.get_config().block_color(plan_date)
    grouped: dict[str, list[dict[str, Any]]] = {block.key: [] for block in blocks}
    outside: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []

    day_offset = 0
    previous: int | None = None
    current: broadcast_blocks.Block | None = None
    for item in build_playout_schedule_items(plan_items):
        row = dict(item)
        clock = broadcast_blocks.seconds_of(_start_time(row.get("start"))) if row.get("start") else None
        if clock is None:
            row.pop("start", None)
            if current is not None:
                grouped[current.key].append(row)
            else:
                issues.append(_local_issue(
                    row, "missing_start", gettext("outside every broadcast block, not sent"),
                ))
            continue
        start = clock + day_offset
        if previous is not None and previous - start > broadcast_blocks.DAY_SECONDS // 2:
            day_offset += broadcast_blocks.DAY_SECONDS
            start += broadcast_blocks.DAY_SECONDS
        previous = start
        current = broadcast_blocks.block_of(start, blocks)
        if current is not None:
            grouped[current.key].append(row)
        else:
            outside.append(row)

    payload: dict[str, Any] = {
        "date": plan_date.isoformat(),
        "status": "planned" if planned else "draft",
        "blocks": [_block_payload(plan_date, block, grouped[block.key], color) for block in blocks],
    }
    if outside:
        payload["items"] = outside
    if not planned and draft:
        payload["status"] = "draft"
    return PlayoutSchedule(payload=payload, issues=issues)


def build_playout_schedule_payload(
    plan_date: date,
    plan_items: list[dict[str, Any]],
    draft: bool,
    planned: bool,
) -> dict[str, Any]:
    """Build the outbound playout schedule payload of a day plan (see above)."""
    return build_playout_schedule(plan_date, plan_items, draft, planned).payload


def _payload_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Return every schedule row of a payload, from its blocks and flat items."""
    rows = [row for row in payload.get("items") or [] if isinstance(row, dict)]
    for block in payload.get("blocks") or []:
        if isinstance(block, dict):
            rows.extend(row for row in block.get("items") or [] if isinstance(row, dict))
    return rows


def _label(labels: dict[str, Any], key: str) -> str:
    """Return the translated label for a code, or the code itself."""
    label = labels.get(key)
    return str(label) if label is not None else key


def _parse_issues(data: dict[str, Any], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collect the rows the playout did not take, with what we sent for them.

    Ondea reports them in ``issues``; older playouts sent lists in
    ``unmatched`` and ``rejected``, which are still accepted.
    """
    by_position = {row.get("position"): row for row in rows if row.get("position") is not None}
    raw: list[tuple[dict[str, Any], str]] = []
    for key, default_reason in (("issues", ""), ("unmatched", "unmatched"), ("rejected", "rejected")):
        value = data.get(key)
        if isinstance(value, list):
            raw.extend((entry, default_reason) for entry in value if isinstance(entry, dict))

    issues = []
    for entry, default_reason in raw:
        position = entry.get("position")
        sent = by_position.get(position, {})
        reason = str(entry.get("reason") or default_reason or "rejected")
        issues.append({
            "position": position,
            "reason": reason,
            "reason_label": _label(ISSUE_REASON_LABELS, reason),
            "detail": str(entry.get("detail") or ""),
            "filename": str(entry.get("filename") or sent.get("filename") or ""),
            "title": str(sent.get("title") or entry.get("title") or ""),
            "media_id": str(sent.get("media_id") or entry.get("media_id") or ""),
            "start": str(sent.get("start") or ""),
        })
    return issues


def _parse_blocks(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the playout's per-block result with a translated action."""
    blocks = []
    for entry in data.get("blocks") or []:
        if not isinstance(entry, dict):
            continue
        action = str(entry.get("action") or "")
        blocks.append({
            "external_id": entry.get("external_id"),
            "block_id": entry.get("block_id"),
            "action": action,
            "action_label": _label(BLOCK_ACTION_LABELS, action),
            "start_datetime": entry.get("start_datetime"),
            "end_datetime": entry.get("end_datetime"),
        })
    return blocks


def send_playout_schedule(
    plan_date: date,
    plan_items: list[dict[str, Any]],
    draft: bool,
    planned: bool,
) -> PlayoutScheduleResult:
    """Send the day's broadcast schedule to the configured playout schedule endpoint."""
    config = PlanungConfig.get_config()
    if not config.is_playout_schedule_configured():
        return PlayoutScheduleResult(
            configured=False,
            sent=0,
            created=None,
            error="",
        )

    schedule = build_playout_schedule(plan_date, plan_items, draft, planned)
    payload = schedule.payload
    sent = len(_payload_rows(payload))

    try:
        response = requests.post(
            config.playout_schedule_url,
            json=payload,
            headers={
                "Content-Type": "application/json",
                "X-API-Key": config.playout_import_api_key,
            },
            timeout=config.playout_import_timeout,
        )
        response.raise_for_status()
        data = response.json()
    except (RequestException, ValueError) as exc:
        logger.exception("Failed to send playout schedule")
        return PlayoutScheduleResult(
            configured=True,
            sent=sent,
            created=None,
            error=str(exc),
            issues=schedule.issues,
        )
    if not isinstance(data, dict):
        data = {}

    parsed = _parse_issues(data, _payload_rows(payload))
    rejected = data.get("rejected")
    if not isinstance(rejected, int) or isinstance(rejected, bool):
        rejected = len(parsed)
    issues = schedule.issues + parsed
    rejected += len(schedule.issues)

    return PlayoutScheduleResult(
        configured=True,
        sent=sent,
        created=data.get("created"),
        error="",
        placeholders_created=data.get("placeholders_created"),
        rejected=rejected,
        issues=issues,
        blocks=_parse_blocks(data),
    )
