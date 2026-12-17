from .models import PlanTemplate
from .models import PlanungConfig
from .models import TagesPlan
from datetime import timedelta
from django.contrib.admin.views.decorators import staff_member_required
from django.http import Http404
from django.http import HttpResponseRedirect
from django.http import JsonResponse
from django.urls import reverse
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET
from django.views.decorators.http import require_POST
from django.views.decorators.http import require_http_methods
from licenses.models import License
from planung.services.anchor_render_service import _placeholder_video
from planung.services.anchor_render_service import get_anchor_job_status
from planung.services.anchor_render_service import render_anchor_preview
from planung.services import period_service
from planung.services.plan_service import delete_day_plan
from planung.services.plan_service import enrich_plan_items
from planung.services.plan_service import \
    save_day_plan as save_day_plan_service
from planung.services.playout_import_service import fetch_playout_missing_media
from planung.services.playout_import_service import send_playout_import
from planung.services.playout_import_service import \
    send_playout_schedule as send_playout_schedule_service
from planung.services.validation_service import PlanningValidationError
from planung.services.validation_service import validate_day_plan_payload
from planung.tasks import anchor_render_chain
from planung.tasks import poll_anchor_render_job
import json
import logging


logger = logging.getLogger(__name__)


@staff_member_required
def get_license_by_number(request, number):
    """Return license details by license number."""
    try:
        # Optimize: fetch license with related video_file in one query
        license = License.objects.select_related('profile', 'video_file').get(number=number)
    except License.DoesNotExist:
        raise Http404(_("License not found or not confirmed."))
    
    # Get author name from profile
    author_name = ""
    sender_responsible = ""
    if license.profile:
        author_name = f"{license.profile.first_name or ''} {license.profile.last_name or ''}".strip()
        sender_responsible = author_name  # Sendeverantwortung is the same as author

    # Get real duration from VideoFile if available, otherwise use License duration
    duration_seconds = int(license.duration.total_seconds())
    if hasattr(license, 'video_file') and license.video_file and license.video_file.duration:
        # Use real video file duration if available via relationship
        duration_seconds = int(license.video_file.duration.total_seconds())
    else:
        # Try to find VideoFile by number (fallback if relationship is not set)
        try:
            from media_files.models import VideoFile
            video_file = VideoFile.objects.filter(number=number).first()
            if video_file and video_file.duration:
                duration_seconds = int(video_file.duration.total_seconds())
        except ImportError:
            pass  # media_files app not available

    return JsonResponse(
        {
            "number": license.number,
            "title": license.title or "",
            "subtitle": license.subtitle or "",
            "duration_seconds": duration_seconds,
            "author": author_name,
            "sender_responsible": sender_responsible,
            "license_id": license.id,
            # Lets the planner flag a forbidden slot while the item is being
            # placed instead of only when the day is saved.
            "youth_protection": _youth_protection_info(license),
        }
    )


def _youth_protection_info(license_obj):
    """Return the enforced broadcast window of a licence, or ``None``."""
    from licenses.models import YouthProtectionWindow

    window = YouthProtectionWindow.enforced_windows().get(
        license_obj.youth_protection_category)
    if window is None:
        return None
    return {
        "category": window.category,
        "label": window.get_category_display(),
        "allowed_from": window.start_time.strftime("%H:%M"),
        "allowed_until": window.end_time.strftime("%H:%M"),
        "window_start_seconds": window._seconds(window.start_time),
        "window_length_seconds": window.length_seconds(),
    }


@require_POST
@staff_member_required
def save_day_plan(request):
    """Save a day plan with the provided data."""
    try:
        data = json.loads(request.body)
        validated = validate_day_plan_payload(data)
        result = save_day_plan_service(validated=validated, user=request.user)
        return JsonResponse(
            {
                "status": result.status,
                "created": result.created,
                "warnings": result.warnings,
            }
        )
    except PlanningValidationError as exc:
        return JsonResponse(
            {
                "error": _("Validation failed"),
                "errors": exc.errors,
                "warnings": exc.warnings,
            },
            status=400,
        )
    except Exception as e:
        logger.exception("Failed to save day plan")
        return JsonResponse({"error": str(e)}, status=400)


@require_http_methods(["GET", "DELETE"])
@staff_member_required
def day_plan_detail(request, iso_date):
    """Retrieve or delete a day plan by ISO date.

    Handles GET and DELETE requests for a specific day plan.
    """
    # Parse ISO date string to date object - timezone-naive
    date_obj = parse_date(iso_date)
    if not date_obj:
        if request.method == "GET":
            raise Http404(_("Bad date format"))
        return JsonResponse({"error": _("Bad date format")}, status=400)

    if request.method == "GET":
        try:
            plan = TagesPlan.objects.get(datum=date_obj)
        except TagesPlan.DoesNotExist:
            return JsonResponse(
                {
                    "date": str(date_obj),
                    "items": [],
                    "draft": False,
                    "planned": False,
                    "comment": "",
                }
            )

        enriched_items = enrich_plan_items(plan.json_plan.get("items", []))
        
        return JsonResponse(
            {
                "date": str(plan.datum),  # ✅ Return the actual date from the database
                "items": enriched_items,
                "draft": plan.json_plan.get("draft", False),
                "planned": plan.json_plan.get("planned", False),
                "comment": plan.kommentar or "",
            }
        )
    elif request.method == "DELETE":
        try:
            delete_day_plan(iso_date=iso_date, user=getattr(request, "user", None))
            return JsonResponse({"status": "deleted"}, status=204)
        except Http404:
            return JsonResponse({"error": _("No plan for this day")}, status=404)
        except ValueError:
            return JsonResponse({"error": _("Bad date format")}, status=400)
    else:
        return JsonResponse({"error": _("Method not allowed")}, status=405)


def compute_week_stats(start_date, weeks):
    """Planned days, broadcast time and fill rate for consecutive weeks.

    Used by the calendar week cards (week_stats) and the admin start page.
    """
    from planung.services import broadcast_blocks

    max_block_seconds = broadcast_blocks.total_seconds(broadcast_blocks.get_blocks())

    end_date = start_date + timedelta(days=(weeks * 7) - 1)
    plans = TagesPlan.objects.filter(datum__range=(start_date, end_date))
    by_date = {plan.datum: plan for plan in plans}
    # Count with the durations the playout gets, as the calendar shows them.
    from planung.services.playout_import_service import actual_durations

    durations = actual_durations([
        item.get("number") for plan in plans for item in plan.json_plan.get("items", [])
    ])

    rows = []
    for week_idx in range(weeks):
        week_start = start_date + timedelta(days=week_idx * 7)
        week_end = week_start + timedelta(days=6)
        planned_days = 0
        total_seconds = 0
        unique_numbers = set()

        for day_offset in range(7):
            day = week_start + timedelta(days=day_offset)
            plan = by_date.get(day)
            if not plan:
                continue
            items = plan.json_plan.get("items", [])
            if items:
                planned_days += 1
            for item in items:
                actual = durations.get(item.get("number"))
                duration = actual.seconds if actual else item.get("duration") or 0
                try:
                    total_seconds += int(duration)
                except Exception:
                    continue
                number = item.get("number")
                if number:
                    unique_numbers.add(str(number))

        max_seconds = max_block_seconds * 7
        fill_rate = round((total_seconds / max_seconds) * 100) if max_seconds > 0 else 0
        rows.append(
            {
                "week_start": week_start.isoformat(),
                "week_end": week_end.isoformat(),
                "planned_days": planned_days,
                "total_seconds": total_seconds,
                "max_seconds": max_seconds,
                "fill_rate": fill_rate,
                "licenses_count": len(unique_numbers),
            }
        )

    return rows


@require_GET
@staff_member_required
def week_stats(request):
    """Return aggregated statistics for 4 consecutive weeks."""
    from datetime import date as dt_date

    start_param = request.GET.get("start")
    if start_param:
        start_date = parse_date(start_param)
    else:
        today = dt_date.today()
        start_date = today - timedelta(days=today.weekday())
    if not start_date:
        return JsonResponse({"error": _("Invalid start date")}, status=400)

    weeks = int(request.GET.get("weeks", 4))
    if weeks < 1:
        weeks = 1
    if weeks > 12:
        weeks = 12

    rows = compute_week_stats(start_date, weeks)
    return JsonResponse({"weeks": rows})


@require_GET
@staff_member_required
def list_templates(request):
    """Return active plan templates for UI selection."""
    templates = PlanTemplate.objects.filter(is_active=True).order_by("name")
    return JsonResponse(
        {
            "templates": [
                {
                    "id": tpl.id,
                    "name": tpl.name,
                    "description": tpl.description,
                }
                for tpl in templates
            ]
        }
    )


@require_POST
@staff_member_required
def apply_template(request):
    """Apply a stored plan template to one target date."""
    payload = json.loads(request.body or "{}")
    target_date = parse_date(payload.get("date") or "")
    template_id = payload.get("template_id")
    overwrite = bool(payload.get("overwrite", False))

    if not target_date:
        return JsonResponse({"error": _("Invalid date")}, status=400)
    if not template_id:
        return JsonResponse({"error": _("Template id is required")}, status=400)

    try:
        template = PlanTemplate.objects.get(pk=int(template_id), is_active=True)
    except (PlanTemplate.DoesNotExist, ValueError):
        return JsonResponse({"error": _("Template not found")}, status=404)

    exists = TagesPlan.objects.filter(datum=target_date).exists()
    if exists and not overwrite:
        return JsonResponse({"error": _("Plan already exists"), "code": "already_exists"}, status=409)

    plan_data = template.json_plan or {}
    data = {
        "date": target_date.isoformat(),
        "items": plan_data.get("items", []),
        "draft": bool(plan_data.get("draft", True)),
        "planned": bool(plan_data.get("planned", False)),
        "comment": payload.get("comment", ""),
    }

    try:
        validated = validate_day_plan_payload(data)
        result = save_day_plan_service(validated=validated, user=request.user)
    except PlanningValidationError as exc:
        return JsonResponse(
            {"error": _("Validation failed"), "errors": exc.errors, "warnings": exc.warnings},
            status=400,
        )

    return JsonResponse({"status": result.status, "created": result.created, "warnings": result.warnings})


@require_POST
@staff_member_required
def copy_plan(request):
    """Copy plan from source date to target date."""
    payload = json.loads(request.body or "{}")
    source_date = parse_date(payload.get("source_date") or "")
    target_date = parse_date(payload.get("target_date") or "")
    overwrite = bool(payload.get("overwrite", False))

    if not source_date or not target_date:
        return JsonResponse({"error": _("Both source and target dates are required")}, status=400)
    if source_date == target_date:
        return JsonResponse({"error": _("Source and target dates must differ")}, status=400)

    try:
        source = TagesPlan.objects.get(datum=source_date)
    except TagesPlan.DoesNotExist:
        return JsonResponse({"error": _("Source plan not found")}, status=404)

    exists = TagesPlan.objects.filter(datum=target_date).exists()
    if exists and not overwrite:
        return JsonResponse({"error": _("Plan already exists"), "code": "already_exists"}, status=409)

    data = {
        "date": target_date.isoformat(),
        "items": source.json_plan.get("items", []),
        "draft": source.json_plan.get("draft", True),
        "planned": source.json_plan.get("planned", False),
        "comment": source.kommentar or "",
    }

    try:
        validated = validate_day_plan_payload(data)
        result = save_day_plan_service(validated=validated, user=request.user)
    except PlanningValidationError as exc:
        return JsonResponse(
            {"error": _("Validation failed"), "errors": exc.errors, "warnings": exc.warnings},
            status=400,
        )

    return JsonResponse({"status": result.status, "created": result.created, "warnings": result.warnings})


@require_GET
@staff_member_required
def playout_missing_media(request):
    """Proxy playout files that exist there but are missing metadata."""
    try:
        page = max(1, int(request.GET.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = max(1, min(500, int(request.GET.get("page_size", 100))))
    except (TypeError, ValueError):
        page_size = 100

    result = fetch_playout_missing_media(page=page, page_size=page_size)
    status_code = 502 if result.error else 200
    return JsonResponse(
        {
            "configured": result.configured,
            "items": result.items,
            "total": result.total,
            "page": result.page,
            "page_size": result.page_size,
            "error": result.error,
        },
        status=status_code,
    )


@require_GET
@staff_member_required
def export_day_plan(request, iso_date):
    """Export plan payload in JSON format for one date."""
    date_obj = parse_date(iso_date)
    if not date_obj:
        return JsonResponse({"error": _("Bad date format")}, status=400)

    try:
        plan = TagesPlan.objects.get(datum=date_obj)
    except TagesPlan.DoesNotExist:
        return JsonResponse({"error": _("No plan for this day")}, status=404)

    return JsonResponse(period_service.day_export(plan))


def _period_days(params):
    """Return the days of the period in from/to, or a 400 response."""
    try:
        return period_service.parse_period(
            parse_date(params.get("from") or ""), parse_date(params.get("to") or ""),
        ), None
    except (period_service.PeriodError, ValueError) as exc:
        return None, JsonResponse({"error": str(exc)}, status=400)


@require_GET
@staff_member_required
def period_check(request):
    """Dry run for a period: what sending each day would do; nothing is sent."""
    days, error = _period_days(request.GET)
    if error:
        return error
    return JsonResponse({"days": period_service.check_period(days)})


@require_POST
@staff_member_required
def period_send_day(request):
    """Send one day of a period with the day plan's services.

    The calendar calls this day by day, so every request is as short as the
    day plan's own buttons and the progress shows per day.
    """
    try:
        data = json.loads(request.body)
    except ValueError:
        return JsonResponse({"error": _("Invalid request")}, status=400)
    date_obj = parse_date(data.get("date") or "")
    if not date_obj:
        return JsonResponse({"error": _("Invalid date")}, status=400)
    actions = [action for action in data.get("actions") or [] if action in period_service.SEND_ACTIONS]
    if not actions:
        return JsonResponse({"error": _("Choose what to send.")}, status=400)
    return JsonResponse(period_service.send_day(date_obj, actions))


@require_GET
@staff_member_required
def period_export(request):
    """Download the day plans of a period as one JSON file (days like the day export)."""
    days, error = _period_days(request.GET)
    if error:
        return error
    response = JsonResponse(period_service.export_period(days), json_dumps_params={"ensure_ascii": False, "indent": 2})
    response["Content-Disposition"] = (
        f'attachment; filename="tagesplaene_{days[0].isoformat()}_{days[-1].isoformat()}.json"'
    )
    return response


def calendar_weeks_view(request):
    """Render the calendar weeks view.

    Implementation of the calendar_weeks_view.
    """
    return HttpResponseRedirect(reverse("admin:calendar_weeks_view"))


@require_GET
@staff_member_required
def playout_config(request):
    """Return playout integration configuration status."""
    config = PlanungConfig.get_config()
    return JsonResponse({
        "import_configured": config.is_playout_import_configured(),
        "schedule_configured": config.is_playout_schedule_configured(),
        "anchor_configured": config.is_anchor_render_configured(),
    })


@require_POST
@staff_member_required
def send_playout_metadata(request):
    """Send planned media metadata to the external playout import endpoint."""
    try:
        data = json.loads(request.body)
        iso_date = data.get("date")
        date_obj = parse_date(iso_date) if iso_date else None
        if not date_obj:
            return JsonResponse({"error": _("Invalid date")}, status=400)

        plan = TagesPlan.objects.filter(datum=date_obj).first()
        if not plan:
            return JsonResponse({"error": _("No plan for this day")}, status=404)

        items = plan.json_plan.get("items", [])
        result = send_playout_import(items)
        return JsonResponse(period_service.import_result_dict(result))
    except Exception as e:
        logger.exception("Failed to send playout metadata")
        return JsonResponse({"error": str(e)}, status=500)


@require_POST
@staff_member_required
def send_playout_schedule(request):
    """Send the day's broadcast schedule to the external playout schedule endpoint."""
    try:
        data = json.loads(request.body)
        iso_date = data.get("date")
        date_obj = parse_date(iso_date) if iso_date else None
        if not date_obj:
            return JsonResponse({"error": _("Invalid date")}, status=400)

        plan = TagesPlan.objects.filter(datum=date_obj).first()
        if not plan:
            return JsonResponse({"error": _("No plan for this day")}, status=404)

        items = plan.json_plan.get("items", [])
        draft = plan.json_plan.get("draft", False)
        planned = plan.json_plan.get("planned", False)

        result = send_playout_schedule_service(
            plan_date=date_obj,
            plan_items=items,
            draft=draft,
            planned=planned,
        )
        return JsonResponse(period_service.schedule_result_dict(result))
    except Exception as e:
        logger.exception("Failed to send playout schedule")
        return JsonResponse({"error": str(e)}, status=500)


@require_POST
@staff_member_required
def render_anchor_preview_view(request):
    """Enqueue anchor render after verifying videos are copied to playout.

    Returns 202 with a Celery task ID — the render runs fully in the background.
    Returns 409 when copy_videos_for_plan is still running and no playout
    VideoFile records exist yet. With force=true, copy_failed is bypassed.
    """
    try:
        data = json.loads(request.body)
        iso_date = data.get("date")
        date_obj = parse_date(iso_date) if iso_date else None
        if not date_obj:
            return JsonResponse({"error": _("Invalid date")}, status=400)

        plan = TagesPlan.objects.filter(datum=date_obj).first()
        if not plan:
            return JsonResponse({"error": _("No plan for this day")}, status=404)
        if not plan.json_plan.get("planned", False):
            return JsonResponse({"error": _("Plan the day first")}, status=400)

        profile = getattr(request.user, "profile", None)
        if not profile:
            return JsonResponse({"error": _("User profile is missing")}, status=400)

        force = bool(data.get("force"))
        state = _check_plan_copy_state(plan)

        if state["status"] == "copying":
            return JsonResponse({
                "error": "videos_still_copying",
                "copy_task_id": plan.copy_task_id,
                "status": "pending",
                "missing": state["missing"],
            }, status=409)

        if state["status"] == "copy_failed" and not force:
            return JsonResponse({
                "error": "copy_failed",
                "copy_task_id": plan.copy_task_id,
                "missing": state["missing"],
                "ready": state["ready"],
            }, status=409)

        async_result = anchor_render_chain.delay(
            plan_date_str=iso_date,
            force=force,
            user_id=request.user.id,
        )
        return JsonResponse({
            "status": "queued",
            "task_id": async_result.id,
            "forced": force and state["status"] == "copy_failed",
        }, status=202)
    except Exception as e:
        logger.exception("Failed to enqueue anchor render")
        return JsonResponse({"error": str(e)}, status=500)


@require_GET
@staff_member_required
def render_anchor_status_view(request, task_id):
    """Return the state and result of an anchor_render_chain Celery task."""
    try:
        from celery.result import AsyncResult

        result = AsyncResult(task_id)
        return JsonResponse({
            "task_id": task_id,
            "state": result.state,
            "result": result.result if result.ready() else None,
        })
    except Exception as e:
        logger.exception("Failed to fetch anchor render task status")
        return JsonResponse({"error": str(e)}, status=500)


@require_GET
@staff_member_required
def anchor_job_status_view(request, job_id):
    """Return the current status of an external anchor renderer job."""
    try:
        result = get_anchor_job_status(job_id)
        status_code = 502 if result.error and result.status != "error" else 200
        if result.error in {"not_configured", "missing_job_id"}:
            status_code = 400
        return JsonResponse({
            "configured": result.configured,
            "job_id": result.job_id,
            "status": result.status,
            "file": result.file,
            "error": result.error,
        }, status=status_code)
    except Exception as e:
        logger.exception("Failed to fetch anchor job status")
        return JsonResponse({"error": str(e)}, status=500)


def _check_plan_copy_state(plan):
    """Combined strategy: Celery AsyncResult + direct VideoFile fallback.

    Returns:
        dict with keys:
          - status: 'ready' | 'copying' | 'copy_failed'
          - missing: list of plan numbers without VideoFile in PLAYOUT
          - ready: list of plan numbers with VideoFile in PLAYOUT
    """
    from celery.result import AsyncResult
    from media_files.models import VideoFile

    celery_state = None
    if plan.copy_task_id:
        async_result = AsyncResult(plan.copy_task_id)
        celery_state = async_result.state
        if celery_state == "SUCCESS":
            celery_state = "ready"
        elif celery_state == "FAILURE":
            celery_state = "copy_failed"
        elif celery_state in {"PROGRESS", "STARTED", "RECEIVED"}:
            celery_state = "copying"

    items = plan.json_plan.get("items", [])
    numbers = [item.get("number") for item in items if item.get("number")]
    if not numbers:
        return {"status": "ready", "missing": [], "ready": []}

    ready_set = set(
        VideoFile.objects.filter(
            number__in=numbers,
            storage_location__storage_type="PLAYOUT",
            is_available=True,
            is_preview=False,
        ).values_list("number", flat=True)
    )
    source_set = set(
        VideoFile.objects.filter(
            number__in=numbers,
            is_available=True,
            is_preview=False,
        ).values_list("number", flat=True)
    )
    missing = [n for n in numbers if n not in ready_set]

    if missing:
        config = PlanungConfig.get_config()
        has_rules = isinstance(config.anchor_placeholder_rules, list) and bool(config.anchor_placeholder_rules)
        has_default = bool(str(config.anchor_default_placeholder_video or "").strip())
        if has_rules or has_default:
            items_by_number = {item.get("number"): item for item in items if item.get("number")}
            missing_without_source = [n for n in missing if n not in source_set]
            license_objs = License.objects.filter(number__in=missing_without_source).select_related("profile")
            licenses_by_number = {lic.number: lic for lic in license_objs}
            for n in missing_without_source:
                item = items_by_number.get(n)
                if not item:
                    continue
                license_obj = licenses_by_number.get(n)
                placeholder = _placeholder_video(license_obj, item, config)
                if placeholder:
                    ready_set.add(n)

    missing = [n for n in numbers if n not in ready_set]
    ready = [n for n in numbers if n in ready_set]

    if not missing:
        return {"status": "ready", "missing": [], "ready": ready}

    if celery_state in {"ready", "copy_failed", "copying"}:
        return {"status": celery_state, "missing": missing, "ready": ready}
    return {"status": "copying", "missing": missing, "ready": ready}
