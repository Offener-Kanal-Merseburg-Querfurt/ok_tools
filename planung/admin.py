# planung/admin.py
from .models import BLOCK_COLOR_FIELDS
from .models import BroadcastBlock
from .models import CalendarWeeksProxy
from .models import PlanChangeLog
from .models import PlanTemplate
from .models import PlanungConfig
from .models import ProgramMailLog
from .models import ProgramMailProxy
from .models import TagesPlan
from datetime import date
from datetime import timedelta
from django import forms
from django.contrib import admin
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import path
from django.urls import reverse
from django.utils.dateparse import parse_date
from django.utils.html import format_html
from django.utils.html import format_html_join
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _
from licenses.models import License
from ok_tools.admin_base import ModelAdmin
from ok_tools.admin_base import TabularInline
from ok_tools.admin_secrets import SecretFieldsMixin
from planung.services import broadcast_blocks
from planung.services import period_service
from planung.services.plan_service import _invalidate_planning_cache
from planung.services.plan_service import enrich_plan_items


@admin.register(TagesPlan)
class TagesPlanAdmin(ModelAdmin):
    """Admin interface for managing TagesPlan entries."""

    list_display = ("datum", "is_draft", "show_items", "kommentar_short")
    readonly_fields = ("preview_plan",)
    fields = ("datum", "preview_plan", "kommentar")

    def get_urls(self):
        """Define custom URLs for the TagesPlan admin.

        Adds a calendar-weeks URL for displaying the weekly calendar
        view.
        """
        urls = super().get_urls()
        custom = [
            path(
                "calendar-weeks/",
                self.admin_site.admin_view(self.calendar_weeks_view),
                name="calendar_weeks_view",
            ),
            path(
                "program-mail/",
                self.admin_site.admin_view(self.program_mail_view),
                name="planung_program_mail",
            ),
        ]
        return custom + urls

    def program_mail_view(self, request):
        """Build, copy and send the weekly programme mail."""
        from .program_mail_views import program_mail_view
        return program_mail_view(request, self.admin_site)

    def calendar_weeks_view(self, request):
        """Display a calendar view with 18 weeks of planning data.

        Shows the status of each day with color coding and icons based
        on planned content.
        """
        version = cache.get("planung_cache_version", 1)
        start_param = request.GET.get("start")
        weeks = request.GET.get("weeks", "18")
        cache_key = f"planung_calendar_weeks_context:{version}:{start_param or 'default'}:{weeks}"
        cached = cache.get(cache_key)
        if cached:
            return TemplateResponse(
                request, "admin/planung/calendar_weeks.html",
                {**self.admin_site.each_context(request), **cached})

        # The day's broadcast blocks (planning settings, or the organization's
        # broadcast start/end while none are set).
        blocks = broadcast_blocks.get_blocks()
        max_block_seconds = broadcast_blocks.total_seconds(blocks)

        today = date.today()
        start = parse_date(start_param) if start_param else None
        if not start:
            start = today - timedelta(weeks=3, days=today.weekday())
        # The grid labels its columns Mon–Sun, so it always starts on a Monday.
        start -= timedelta(days=start.weekday())

        try:
            weeks_count = max(1, min(int(weeks), 52))
        except (TypeError, ValueError):
            weeks_count = 18
        days = [
            start + timedelta(days=i)
            for i in range(weeks_count * 7)
        ]

        # 1. status-dictionary
        plans = {}
        # range is 83 days (0-based → 12*7 - 1)
        end_date = start + timedelta(days=len(days) - 1)
        author_cache = {}

        for plan in TagesPlan.objects.filter(
            datum__range=(start, end_date)
        ):
            items = plan.json_plan.get("items", [])
            enriched_items = enrich_plan_items(items)

            # Calculate total duration within the block only
            total = 0
            outside_block_count = 0
            for item in enriched_items:
                start_str = item.get("start", "")
                duration = item.get("duration", 0)
                if not start_str or not duration:
                    continue
                # Parse start time to seconds
                parts = start_str.split(":")
                start_h = int(parts[0]) if len(parts) > 0 else 0
                start_m = int(parts[1]) if len(parts) > 1 else 0
                start_s = int(parts[2]) if len(parts) > 2 else 0
                item_start_sec = start_h * 3600 + start_m * 60 + start_s
                item_end_sec = item_start_sec + duration

                in_blocks = broadcast_blocks.seconds_in_blocks(item_start_sec, item_end_sec, blocks)
                if not in_blocks:
                    outside_block_count += 1
                    continue
                total += in_blocks

            search_tokens = []
            for item in items:
                if item.get("number"):
                    search_tokens.append(str(item.get("number")))
                if item.get("title"):
                    search_tokens.append(str(item.get("title")))
                if item.get("subtitle"):
                    search_tokens.append(str(item.get("subtitle")))
                if item.get("sender_responsible"):
                    search_tokens.append(str(item.get("sender_responsible")))
                if item.get("author"):
                    search_tokens.append(str(item.get("author")))

                # Fallback: resolve author from License profile when day-plan item
                # does not carry sender_responsible/author fields.
                if not item.get("sender_responsible") and not item.get("author"):
                    number = item.get("number")
                    if number:
                        if number not in author_cache:
                            author_name = ""
                            try:
                                lic = License.objects.filter(number=number).select_related("profile").first()
                                if lic and lic.profile:
                                    author_name = f"{lic.profile.first_name or ''} {lic.profile.last_name or ''}".strip()
                            except Exception:
                                author_name = ""
                            author_cache[number] = author_name

                        if author_cache.get(number):
                            search_tokens.append(author_cache[number])
            if plan.kommentar:
                search_tokens.append(str(plan.kommentar))

            has_live = any(item.get("is_live") for item in enriched_items)

            plans[str(plan.datum)] = {
                "seconds": total,
                "draft": plan.json_plan.get("draft", False),
                "planned": plan.json_plan.get("planned", False),
                "comment": plan.kommentar or "",
                "search_text": " ".join(search_tokens).lower(),
                "has_live": has_live,
                "outside_block_count": outside_block_count,
            }

        # 2. forming weeks
        weeks = []
        for i in range(0, len(days), 7):  # ← use all days list
            week_days = []
            for day in days[i: i + 7]:
                iso = day.isoformat()
                info = plans.get(
                    iso,
                    {
                        "seconds": 0,
                        "draft": False,
                        "planned": False,
                        "comment": "",
                        "search_text": "",
                        "outside_block_count": 0,
                    },
                )

                remaining_seconds = max(max_block_seconds - info["seconds"], 0)
                remaining_minutes = (remaining_seconds + 59) // 60

                has_comment = bool(info.get("comment"))
                is_planned = bool(info.get("planned"))
                is_draft = bool(info["draft"])
                seconds = info["seconds"]
                outside_block_count = info.get("outside_block_count", 0)
                is_full = seconds >= max_block_seconds
                is_partial = 0 < seconds < max_block_seconds
                has_outside = outside_block_count > 0 and seconds == 0

                # Determine background colors
                if is_planned or (is_full and not is_draft):
                    cell_cls = "bg-success text-white"
                elif is_full:
                    cell_cls = "bg-info text-white"
                elif is_partial:
                    cell_cls = "bg-warning"
                elif has_outside:
                    cell_cls = "bg-outside"
                elif has_comment:
                    cell_cls = "bg-info"
                else:
                    cell_cls = ""

                # Determine icon flags (multiple can be shown simultaneously)
                show_check = is_planned or (is_full and not is_draft)
                show_pencil = is_full and is_draft and not is_planned
                show_clock = is_partial and not is_planned
                show_outside = outside_block_count > 0
                show_live = info.get("has_live", False)

                # Strict status mapping for frontend filtering
                if show_check:
                    data_status = "planned"
                elif show_pencil or show_clock:
                    data_status = "draft"
                elif show_outside:
                    data_status = "outside"
                elif has_comment:
                    data_status = "comment"
                else:
                    data_status = "empty"

                week_days.append(
                    {
                        "date": day,
                        "iso": iso,
                        "cls": cell_cls,
                        "data_status": data_status,
                        "search": info.get("search_text", ""),
                        "has_comment": has_comment,
                        "show_check": show_check,
                        "show_pencil": show_pencil,
                        "show_clock": show_clock,
                        "show_outside": show_outside,
                        "show_live": show_live,
                        "remaining_minutes": remaining_minutes if show_clock else 0,
                    }
                )

            weeks.append(
                {
                    "num": week_days[0]["date"].isocalendar()[1],
                    "days": week_days,
                }
            )

        weekday_names = [
            _("Mon"),
            _("Tue"),
            _("Wed"),
            _("Thu"),
            _("Fri"),
            _("Sat"),
            _("Sun"),
        ]
        config = PlanungConfig.get_config()
        # Each weekday's header shows the colour its blocks get in the playout.
        weekday_headers = [
            {"name": name, "color": getattr(config, field)}
            for name, field in zip(weekday_names, BLOCK_COLOR_FIELDS)
        ]

        context = {
            "title": _("Calendar Weeks – Broadcast Planning"),
            "weeks": weeks,
            "weekday_headers": weekday_headers,
            "period_max_days": period_service.MAX_PERIOD_DAYS,
            "current_week": today.isocalendar()[1],
            "broadcast_blocks": [block.as_dict() for block in blocks],
            "calendar_start": start.isoformat(),
            "calendar_weeks": weeks_count,
            "show_api_docs": config.is_playout_api_configured(),
        }
        cache.set(cache_key, context, timeout=300)
        # The admin context (sidebar, header) is per user and not cached.
        return TemplateResponse(
            request, "admin/planung/calendar_weeks.html",
            {**self.admin_site.each_context(request), **context})

    def is_draft(self, obj):
        """Return whether the plan is marked as draft.

        Used as a status column in the admin list view.
        """
        if obj.json_plan.get("draft", False):
            return mark_safe('<svg viewBox="0 0 24 24" fill="none" stroke="#888" stroke-width="2" width="18" height="18" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>')
        else:
            return mark_safe('<svg viewBox="0 0 24 24" fill="none" stroke="#0074D9" stroke-width="2.5" width="18" height="18" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>')
    is_draft.short_description = _("Draft?")

    def show_items(self, obj):
        """Return the count of planned items in this TagesPlan.

        Used as a column in the admin list view.
        """
        return len(obj.json_plan.get("items", []))

    show_items.short_description = _("Planned items")

    def kommentar_short(self, obj):
        """Return a shortened version of the comment for display in the admin list.

        Truncates to 50 characters with ellipsis if longer.
        """
        return (obj.kommentar[:50] + "...") if obj.kommentar else "-"

    kommentar_short.short_description = _("Comment")

    def preview_plan(self, obj):
        """Generate an HTML table preview of the planned items.

        Shows start time, license title with link, author, and duration for each
        item.
        """
        items = obj.json_plan.get("items", [])
        if not items:
            return "-"

        rows = []
        for item in items:
            number = item.get("number")
            author_name = item.get("author", "")
            
            try:
                lic = License.objects.get(number=number)
                url = f"/admin/licenses/license/{lic.id}/change/"
                link = format_html('<a href="{}">{} – {}</a>', url, number, lic.title)
                
                # Get author from license if not in item
                if not author_name and lic.profile:
                    author_name = f"{lic.profile.first_name or ''} {lic.profile.last_name or ''}".strip()
            except License.DoesNotExist:
                link = format_html('{} ({})', number, _('not found'))

            # Format duration as MM:SS
            duration_seconds = item.get('duration', 0)
            duration_mins = duration_seconds // 60
            duration_secs = duration_seconds % 60
            duration_formatted = f"{duration_mins}:{duration_secs:02d}"

            rows.append((
                item.get('start'),
                link,
                author_name or "-",
                duration_formatted,
            ))

        return format_html(
            "<table style='width:100%;border-collapse:collapse;'>"
            "<tr><th style='border-bottom:1px solid var(--ok-line-2, #ccc);'>{}</th>"
            "<th style='border-bottom:1px solid var(--ok-line-2, #ccc);'>{}</th>"
            "<th style='border-bottom:1px solid var(--ok-line-2, #ccc);'>{}</th>"
            "<th style='border-bottom:1px solid var(--ok-line-2, #ccc);'>{}</th></tr>"
            "{}</table>",
            _('Start'),
            _('License'),
            _('Author'),
            _('Duration'),
            format_html_join(
                '',
                '<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>',
                rows,
            ),
        )

    preview_plan.short_description = _("Planned items (preview)")


@admin.register(CalendarWeeksProxy)
class CalendarWeeksAdmin(ModelAdmin):
    """Menu entry that redirects straight to /calendar-weeks/."""

    def has_add_permission(self, request):
        """Disable the "Add" button for the calendar weeks proxy model.

        Users should add plans through the calendar interface instead.
        """
        return False  # hide "Add" button

    def changelist_view(self, request, extra_context=None):
        """Redirect the changelist view to the calendar weeks view.

        This makes the menu item go directly to the calendar interface.
        """
        url = reverse("admin:calendar_weeks_view")
        return HttpResponseRedirect(url)


@admin.register(ProgramMailProxy)
class ProgramMailAdmin(ModelAdmin):
    """Menu entry that opens the programme mail page."""

    def has_module_permission(self, request):
        """Show the entry to everybody who may use the page."""
        from .program_mail_views import can_use_program_mail
        return can_use_program_mail(request.user)

    def has_view_permission(self, request, obj=None):
        """Same rule as the page itself."""
        from .program_mail_views import can_use_program_mail
        return can_use_program_mail(request.user)

    def has_add_permission(self, request):
        """Nothing to add here."""
        return False

    def has_change_permission(self, request, obj=None):
        """Nothing to change here."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Nothing to delete here."""
        return False

    def changelist_view(self, request, extra_context=None):
        """Open the programme mail page."""
        return HttpResponseRedirect(reverse("admin:planung_program_mail"))


@admin.register(ProgramMailLog)
class ProgramMailLogAdmin(ModelAdmin):
    """Read-only list of the programme mails that were sent."""

    list_display = ("sent_at", "subject", "period_start", "period_end", "source", "is_change", "sent_by")
    list_filter = ("source", "is_change")
    search_fields = ("subject", "recipients")
    date_hierarchy = "sent_at"
    readonly_fields = (
        "sent_at", "sent_by", "period_start", "period_end", "source", "is_change",
        "recipients", "subject", "body",
    )
    fields = readonly_fields

    def has_add_permission(self, request):
        """Entries are written when a mail is sent."""
        return False

    def has_change_permission(self, request, obj=None):
        """The log is not edited."""
        return False


@admin.register(PlanTemplate)
class PlanTemplateAdmin(ModelAdmin):
    """Admin for reusable day plan templates."""

    list_display = ("name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("name", "description")
    readonly_fields = ("created_at", "updated_at")
    fields = ("name", "description", "json_plan", "is_active", "created_at", "updated_at")


class BroadcastBlockFormSet(BaseInlineFormSet):
    """Refuses broadcast blocks that overlap on the 24-hour clock."""

    def clean(self):
        """Check the blocks that stay after this save against each other."""
        super().clean()
        blocks = []
        for form in self.forms:
            data = getattr(form, "cleaned_data", None) or {}
            if not data or data.get("DELETE") or not data.get("start") or not data.get("end"):
                continue
            blocks.append(broadcast_blocks.make_block("", data.get("name") or "?", data["start"], data["end"]))
        errors = broadcast_blocks.overlap_errors(blocks)
        if errors:
            raise ValidationError(errors)


class BroadcastBlockInline(TabularInline):
    """The day's broadcast blocks, edited on the planning configuration."""

    model = BroadcastBlock
    formset = BroadcastBlockFormSet
    fields = ("name", "start", "end", "key")
    readonly_fields = ("key",)
    extra = 0
    verbose_name = _("Broadcast block")
    verbose_name_plural = _("Broadcast blocks")


@admin.register(PlanungConfig)
class PlanungConfigAdmin(SecretFieldsMixin, ModelAdmin):
    """Admin interface for planning module configuration."""

    secret_fields = ('playout_import_api_key', 'anchor_render_api_key')
    inlines = (BroadcastBlockInline,)
    # Shows the broadcast blocks, their weekday colours and a week preview
    # together in place of the colour fieldset.
    change_form_template = "admin/planung/planungconfig/change_form.html"

    fieldsets = (
        (_('Playout Import'), {
            'fields': (
                'playout_import_url',
                'playout_import_api_key',
                'playout_import_timeout',
                'playout_missing_url',
                'playout_missing_sync_enabled',
                'playout_missing_sync_interval_minutes',
                'playout_missing_page_size',
            ),
            'description': _(
                'When configured, the Plan! action sends planned media metadata to '
                'the external playout import endpoint. The missing metadata settings '
                'can periodically query playout for files that still need metadata.'
            ),
        }),
        (_('Playout Schedule'), {
            'fields': (
                'playout_schedule_url',
            ),
            'description': _(
                'When configured, "Send schedule" sends the day\'s broadcast '
                'schedule to the external playout schedule endpoint: one block per '
                'broadcast block below, with exactly its start and end; items that '
                'start outside every block are sent outside the blocks. Without '
                'broadcast blocks the day has one block "Sendeblock" from the '
                'broadcast start to end of the organization settings.'
            ),
        }),
        (_('Colour per weekday'), {
            'classes': ('ok-block-colors',),
            'fields': (
                ('block_color_mo', 'block_color_di', 'block_color_mi', 'block_color_do'),
                ('block_color_fr', 'block_color_sa', 'block_color_so'),
            ),
            'description': _(
                'Every broadcast block of a day is shown in the playout calendar in '
                'the colour of the day\'s weekday, e.g. Monday blue, Tuesday red. '
                'A block running past midnight keeps the colour of its plan day.'
            ),
        }),
        (_('Programme mail'), {
            'fields': (
                'program_mail_to',
                'program_mail_bcc',
                'program_mail_from',
                'program_mail_reply_to',
                'program_mail_subject',
                'program_mail_change_prefix',
                'program_mail_intro',
                'program_mail_change_intro',
                'program_mail_outro',
            ),
            'description': _(
                'Recipients and texts of the weekly programme mail (Planung → '
                'Programme mail). The programme itself is inserted between the text '
                'before and the text after it.'
            ),
        }),
        (_('Anchor Render'), {
            'fields': (
                'anchor_render_url',
                'anchor_render_api_key',
                'anchor_render_timeout',
                'anchor_contribution_duration_seconds',
                'anchor_output_filename_pattern',
                'anchor_output_playout_directory',
                'anchor_playout_path_prefix',
                'anchor_default_placeholder_video',
                'anchor_placeholder_rules',
            ),
            'description': _(
                'When configured, planned days can be sent to the external '
                'anchor renderer to create a programme preview video.'
            ),
        }),
    )

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        """Pick the weekday colours of the broadcast blocks with a colour picker."""
        if db_field.name in BLOCK_COLOR_FIELDS:
            kwargs["widget"] = forms.TextInput(attrs={
                "type": "color",
                "style": "width: 4rem; height: 2.25rem; padding: 2px; cursor: pointer;",
            })
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        """Add the week preview of the broadcast blocks as the playout shows them."""
        config = PlanungConfig.get_config()
        today = date.today()
        monday = today + timedelta(days=(7 - today.weekday()) % 7)
        colors = [getattr(config, field).lower() for field in BLOCK_COLOR_FIELDS]
        preview = broadcast_blocks.week_preview(broadcast_blocks.get_blocks(), colors, monday)
        default = broadcast_blocks.default_block()
        preview["script"] = {
            "days": [
                {"short": day["short"], "date": day["date"], "field": field}
                for day, field in zip(preview["days"], BLOCK_COLOR_FIELDS)
            ],
            "default": {
                "name": default.name,
                "start": broadcast_blocks.clock(default.start)[:5],
                "end": broadcast_blocks.clock(default.end)[:5],
            },
        }
        extra_context = {**(extra_context or {}), "block_preview": preview}
        return super().change_view(request, object_id, form_url, extra_context)

    def save_related(self, request, form, formsets, change):
        """Save the blocks and drop the cached calendar, which shows them."""
        super().save_related(request, form, formsets, change)
        _invalidate_planning_cache()

    def has_add_permission(self, request):
        """Only one config instance allowed."""
        return not PlanungConfig.objects.exists()

    def has_delete_permission(self, request, obj=None):
        """Prevent deletion of config."""
        return False


@admin.register(PlanChangeLog)
class PlanChangeLogAdmin(ModelAdmin):
    """Read-only audit entries for day plan changes."""

    list_display = ("created_at", "plan_date", "action", "changed_by")
    list_filter = ("action", "created_at")
    search_fields = ("plan_date",)
    readonly_fields = ("plan_date", "action", "old_payload", "new_payload", "changed_by", "created_at")

    def has_add_permission(self, request):
        """Disable manual creation of log records."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Disable deleting audit records from admin."""
        return False
