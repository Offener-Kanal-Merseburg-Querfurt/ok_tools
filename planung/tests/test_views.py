from datetime import timedelta
from django.test import override_settings
from django.urls import reverse
from licenses.models import License
from licenses.models import default_category
from planung.models import TagesPlan
from planung.services.playout_import_service import PlayoutImportResult
from planung.services.playout_import_service import PlayoutMissingMediaResult
from planung.services.playout_import_service import PlayoutScheduleResult
from unittest.mock import patch
import json
import pytest


@pytest.fixture
def staff_user(user):
    """Upgrade default user fixture to staff user for admin-protected endpoints."""
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    return user


@pytest.fixture
def license_obj(staff_user):
    """Create one license used by API tests."""
    profile = staff_user.profile
    profile.verified = True
    profile.save()
    return License.objects.create(
        profile=profile,
        category=default_category(),
        title="Planning API License",
        subtitle="",
        description="",
        duration=timedelta(minutes=20),
        further_persons="",
        suggested_date=None,
        repetitions_allowed=True,
        media_authority_exchange_allowed=True,
        youth_protection_necessary=False,
        store_in_ok_media_library=True,
    )


@pytest.mark.django_db
def test__planung__get_license_endpoint(client, staff_user, license_obj):
    """License endpoint returns metadata for known license number."""
    client.force_login(staff_user)
    response = client.get(f"/api/license/{license_obj.number}/")
    assert response.status_code == 200
    data = response.json()
    assert data["number"] == license_obj.number
    assert data["title"] == "Planning API License"


@pytest.mark.django_db
def test__planung__day_plan_crud_flow(client, staff_user, license_obj):
    """POST/GET/DELETE workflow works for day plan endpoint."""
    client.force_login(staff_user)

    payload = {
        "date": "2026-02-10",
        "items": [
            {
                "number": license_obj.number,
                "start": "18:00:00",
                "duration": 1200,
                "title": "Planning API License",
                "subtitle": "",
            }
        ],
        "draft": True,
        "comment": "API test",
    }
    post_resp = client.post(
        reverse("save_day_plan"),
        data=payload,
        content_type="application/json",
    )
    assert post_resp.status_code == 200
    assert TagesPlan.objects.filter(datum="2026-02-10").exists()

    get_resp = client.get("/api/day-plan/2026-02-10/")
    assert get_resp.status_code == 200
    get_data = get_resp.json()
    assert get_data["date"] == "2026-02-10"
    assert get_data["draft"] is True
    assert len(get_data["items"]) == 1

    del_resp = client.delete("/api/day-plan/2026-02-10/")
    assert del_resp.status_code == 204
    assert not TagesPlan.objects.filter(datum="2026-02-10").exists()


@pytest.mark.django_db
def test__planung__save_day_plan_validation_error(client, staff_user, license_obj):
    """Endpoint returns structured validation errors for invalid payload."""
    client.force_login(staff_user)
    payload = {
        "date": "2026-02-10",
        "items": [
            {"number": license_obj.number, "start": "18:00:00", "duration": 1200},
            {"number": license_obj.number + 1, "start": "18:10:00", "duration": 1200},
        ],
        "draft": True,
    }
    response = client.post(
        reverse("save_day_plan"),
        data=payload,
        content_type="application/json",
    )
    assert response.status_code == 400
    body = response.json()
    assert body["error"]
    assert isinstance(body.get("errors"), list)
    assert len(body["errors"]) > 0


@pytest.mark.django_db
def test__planung__week_stats_endpoint(client, staff_user):
    """Week stats endpoint responds with aggregated week rows."""
    client.force_login(staff_user)
    response = client.get("/api/planning/week-stats/?start=2026-02-09&weeks=2")
    assert response.status_code == 200
    data = response.json()
    assert "weeks" in data
    assert len(data["weeks"]) == 2


@pytest.mark.django_db
def test__planung__calendar_weeks_view__injects_js_csrf_token(client, staff_user):
    """Calendar weeks admin view exposes a CSRF token for AJAX write actions."""
    client.force_login(staff_user)
    response = client.get("/admin/planung/tagesplan/calendar-weeks/")
    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "const PLANNING_CSRF_TOKEN = '" in content
    assert "const PLANNING_CSRF_TOKEN = 'NOTPROVIDED'" not in content


@pytest.mark.django_db
@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
)
def test__planung__plan_action__does_not_send_playout_automatically(client, staff_user, license_obj):
    """Planning a day no longer triggers outbound playout calls automatically."""
    client.force_login(staff_user)

    payload = {
        "date": "2026-02-10",
        "items": [
            {
                "number": license_obj.number,
                "start": "18:00:00",
                "duration": 1200,
                "title": "Planning API License",
                "subtitle": "",
            }
        ],
        "planned": True,
        "comment": "API test",
    }

    with patch("planung.views.send_playout_import") as mocked_import, patch(
        "planung.views.send_playout_schedule_service"
    ) as mocked_schedule:
        response = client.post(
            reverse("save_day_plan"),
            data=payload,
            content_type="application/json",
        )

    assert response.status_code == 200
    mocked_import.assert_not_called()
    mocked_schedule.assert_not_called()
    body = response.json()
    assert "playout_import" not in body
    assert "playout_schedule" not in body


@pytest.mark.django_db
def test__planung__playout_missing_media_endpoint(client, staff_user):
    """Endpoint proxies playout files that are missing metadata."""
    client.force_login(staff_user)
    import_result = PlayoutMissingMediaResult(
        configured=True,
        items=[{"id": 123, "filename": "clip01.mp4"}],
        total=1,
        page=1,
        page_size=100,
        error="",
    )

    with patch("planung.views.fetch_playout_missing_media", return_value=import_result) as mocked_fetch:
        response = client.get(reverse("planning_playout_missing"), {"page": "1", "page_size": "100"})

    assert response.status_code == 200
    mocked_fetch.assert_called_once_with(page=1, page_size=100)
    body = response.json()
    assert body["items"] == [{"id": 123, "filename": "clip01.mp4"}]
    assert body["total"] == 1
    assert body["configured"] is True


@pytest.mark.django_db
def test__planung__playout_metadata_endpoint(client, staff_user, license_obj):
    """Separate endpoint sends playout metadata for a planned day."""
    client.force_login(staff_user)
    TagesPlan.objects.create(
        datum="2026-02-10",
        json_plan={
            "items": [{"number": license_obj.number, "start": "18:00:00", "duration": 1200, "title": "Test"}],
            "draft": False,
            "planned": True,
        },
    )
    import_result = PlayoutImportResult(
        configured=True,
        sent=1,
        matched=1,
        unmatched=[],
        error="",
    )

    with patch("planung.views.send_playout_import", return_value=import_result) as mocked_import:
        response = client.post(
            reverse("planning_playout_metadata"),
            data=json.dumps({"date": "2026-02-10"}),
            content_type="application/json",
        )

    assert response.status_code == 200
    mocked_import.assert_called_once()
    body = response.json()
    assert body["configured"] is True
    assert body["sent"] == 1


@pytest.mark.django_db
def test__planung__playout_schedule_endpoint(client, staff_user, license_obj):
    """Separate endpoint sends playout schedule for a planned day."""
    client.force_login(staff_user)
    TagesPlan.objects.create(
        datum="2026-02-10",
        json_plan={
            "items": [{"number": license_obj.number, "start": "18:00:00", "duration": 1200, "title": "Test"}],
            "draft": False,
            "planned": True,
        },
    )
    schedule_result = PlayoutScheduleResult(
        configured=True,
        sent=1,
        created=1,
        rejected=0,
        error="",
        issues=[{"position": 1, "reason": "overlap", "reason_label": "overlap", "title": "Test"}],
        blocks=[{"external_id": "oktools-plan-2026-02-10", "action": "updated"}],
    )

    with patch("planung.views.send_playout_schedule_service", return_value=schedule_result) as mocked_schedule:
        response = client.post(
            reverse("planning_playout_schedule"),
            data=json.dumps({"date": "2026-02-10"}),
            content_type="application/json",
        )

    assert response.status_code == 200
    mocked_schedule.assert_called_once()
    body = response.json()
    assert body["configured"] is True
    assert body["created"] == 1
    assert body["rejected"] == 0
    assert body["issues"][0]["reason"] == "overlap"
    assert body["blocks"][0]["action"] == "updated"


@pytest.mark.django_db
def test__planung__playout_payloads_carry_owner_sender(license_obj):
    """Schedule and metadata pushes send the sender from the owner's profile."""
    from datetime import date
    from media_files.models import StorageLocation
    from media_files.models import VideoFile
    from planung.services.playout_import_service import build_playout_import_items
    from planung.services.playout_import_service import build_playout_schedule_payload
    from registration.models import MediaAuthority

    profile = license_obj.profile
    profile.media_authority = MediaAuthority.objects.create(name="OK Dessau")
    profile.save()
    storage = StorageLocation.objects.create(
        name="Sender Playout", storage_type="PLAYOUT", path="/mnt/playout/",
    )
    VideoFile.objects.create(
        number=license_obj.number,
        filename="sender_clip.mp4",
        storage_location=storage,
        file_path="sender_clip.mp4",
        duration=timedelta(minutes=20),
    )
    plan_items = [{"number": license_obj.number, "start": "18:00:00", "duration": 1200}]

    schedule = build_playout_schedule_payload(date(2026, 2, 10), plan_items, draft=False, planned=True)
    metadata = build_playout_import_items(plan_items)

    from planung.services.playout_import_service import _payload_rows

    assert _payload_rows(schedule)[0]["sender"] == "OK Dessau"
    assert metadata[0]["sender"] == "OK Dessau"


@pytest.mark.django_db
def test__planung__calendar_weeks_view__starts_on_monday(client, staff_user):
    """A start that is not a Monday (e.g. shifted by a DST bug) snaps back to its Monday."""
    client.force_login(staff_user)

    response = client.get("/admin/planung/tagesplan/calendar-weeks/?start=2026-10-04&weeks=18")

    assert response.status_code == 200
    assert response.context["calendar_start"] == "2026-09-28"


@pytest.mark.django_db
def test__planung__calendar_weeks_view__shows_broadcast_blocks(client, staff_user):
    """The calendar shows every broadcast block and counts their time together."""
    from django.core.cache import cache
    from planung.models import BroadcastBlock
    from planung.models import PlanungConfig
    from planung.views import compute_week_stats

    config = PlanungConfig.get_config()
    BroadcastBlock.objects.create(config=config, name="Tagesblock", start="10:00", end="14:00")
    BroadcastBlock.objects.create(config=config, name="Abendblock", start="18:00", end="22:00")
    cache.clear()
    client.force_login(staff_user)

    response = client.get("/admin/planung/tagesplan/calendar-weeks/?start=2026-12-14&weeks=1")

    assert response.status_code == 200
    blocks = response.context["broadcast_blocks"]
    assert [(b["name"], b["start"], b["end"]) for b in blocks] == [
        ("Tagesblock", "10:00", "14:00"), ("Abendblock", "18:00", "22:00"),
    ]
    assert 'id="planningBroadcastBlocks"' in response.content.decode()
    from datetime import date

    assert compute_week_stats(date(2026, 12, 14), 1)[0]["max_seconds"] == 8 * 3600 * 7


@pytest.mark.django_db
def test__planung__config_admin_edits_broadcast_blocks(admin_client):
    """The planning configuration page carries the broadcast blocks inline."""
    from planung.models import PlanungConfig

    PlanungConfig.get_config()
    response = admin_client.get(reverse("admin:planung_planungconfig_change", args=[1]))

    assert response.status_code == 200
    assert "broadcast_blocks-TOTAL_FORMS" in response.content.decode()


@pytest.mark.django_db
def test__planung__config_admin_shows_weekday_colour_pickers(admin_client):
    """The configuration page has a colour picker per weekday, pre-filled."""
    from planung.models import BLOCK_COLOR_FIELDS
    from planung.models import PlanungConfig

    PlanungConfig.get_config()
    html = admin_client.get(reverse("admin:planung_planungconfig_change", args=[1])).content.decode()

    for field in BLOCK_COLOR_FIELDS:
        assert f'name="{field}"' in html
    assert html.count('type="color"') >= 7
    assert 'value="#2563eb"' in html and 'value="#dc2626"' in html


@pytest.mark.django_db
def test__planung__config_admin_groups_blocks_colours_and_preview(admin_client):
    """Blocks, weekday colours and the week preview stand together, the preview as in the playout."""
    from freezegun import freeze_time
    from planung.models import BroadcastBlock
    from planung.models import PlanungConfig

    config = PlanungConfig.get_config()
    config.block_color_di = "#00AA00"
    config.save()
    BroadcastBlock.objects.create(config=config, name="Prime 18-20", start="18:00", end="20:00")
    BroadcastBlock.objects.create(config=config, name="Tagesblock", start="10:00", end="14:00")

    with freeze_time("2026-12-17"):  # Thursday: the preview starts Monday 21.12.
        html = admin_client.get(reverse("admin:planung_planungconfig_change", args=[1])).content.decode()

    assert html.count('name="broadcast_blocks-TOTAL_FORMS"') == 1
    group = html.index('id="broadcast-block-settings"')
    inline = html.index('name="broadcast_blocks-TOTAL_FORMS"')
    colours = html.index('name="block_color_mo"')
    preview = html.index('id="block-week-preview"')
    assert group < inline < colours < preview
    assert html.index("Prime 18-20 Mo 21.12.2026") < html.index("Prime 18-20 So 27.12.2026")
    assert html.index("Tagesblock Mo 21.12.2026") < html.index("Prime 18-20 Mo 21.12.2026")
    assert "background: #2563eb30; border-left: 4px solid #2563eb" in html
    assert "background: #00aa0030; border-left: 4px solid #00aa00" in html
    assert "18:00–20:00" in html
    assert '"field": "block_color_mo"' in html


@pytest.mark.django_db
def test__planung__config_admin_preview_without_blocks_shows_sendeblock(admin_client):
    """Without blocks the preview has the one Sendeblock from the organization's broadcast times."""
    from freezegun import freeze_time
    from planung.models import PlanungConfig

    PlanungConfig.get_config()
    with patch.multiple(
        "registration.organization_config",
        get_broadcast_start=lambda: "06:00",
        get_broadcast_end=lambda: "23:00",
    ), freeze_time("2026-12-21"):  # a Monday starts its own week
        html = admin_client.get(reverse("admin:planung_planungconfig_change", args=[1])).content.decode()

    assert "Sendeblock Mo 21.12.2026" in html
    assert "Sendeblock So 27.12.2026" in html
    assert "06:00–23:00" in html


def test__planung__week_preview_rows_by_start_with_playout_names():
    """The preview has one row per block by start, the playout name and weekday colour per cell."""
    from datetime import date
    from planung.services import broadcast_blocks

    blocks = [
        broadcast_blocks.make_block("abend", "Abend", "18:00", "02:00"),
        broadcast_blocks.make_block("tag", "Tag", "10:00", "14:00"),
    ]
    colors = ["#000001", "#000002", "#000003", "#000004", "#000005", "#000006", "#000007"]
    preview = broadcast_blocks.week_preview(blocks, colors, date(2026, 12, 21))

    assert [day["short"] for day in preview["days"]] == ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    assert [row["name"] for row in preview["rows"]] == ["Tag", "Abend"]
    assert preview["rows"][1]["time"] == "18:00–02:00"
    assert preview["rows"][1]["cells"][3] == {"name": "Abend Do 24.12.2026", "color": "#000004"}


@pytest.mark.django_db
def test__planung__config_admin_form_validates_weekday_colours(rf, admin_user):
    """The admin form keeps a valid colour and rejects one that is not #RRGGBB."""
    from django.contrib import admin
    from django.forms.models import model_to_dict
    from planung.models import PlanungConfig

    config = PlanungConfig.get_config()
    request = rf.get("/")
    request.user = admin_user
    form_class = admin.site._registry[PlanungConfig].get_form(request, config)
    data = {key: value for key, value in model_to_dict(config).items() if value is not None}

    form = form_class(data={**data, "block_color_di": "#00ff00"}, instance=config)
    assert form.is_valid(), form.errors
    assert form.cleaned_data["block_color_di"] == "#00ff00"

    form = form_class(data={**data, "block_color_di": "red"}, instance=config)
    assert not form.is_valid()
    assert "block_color_di" in form.errors


@pytest.mark.django_db
def test__planung__calendar_shows_weekday_colours(admin_client):
    """The calendar's weekday headers carry the colour of the day's blocks."""
    html = admin_client.get("/admin/planung/tagesplan/calendar-weeks/").content.decode()

    assert "border-bottom: 4px solid #2563eb" in html
    assert "border-bottom: 4px solid #0891b2" in html


@pytest.mark.django_db
@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
)
def test__planung__manual_time_flag_is_saved_and_loaded(client, staff_user, license_obj):
    """A start set by hand keeps its flag through save, reload and copying the day."""
    client.force_login(staff_user)
    payload = {
        "date": "2026-12-16",
        "items": [
            {"number": license_obj.number, "start": "10:00:00", "duration": 600},
            {"number": license_obj.number + 1, "start": "10:50:00", "duration": 600, "manual_time": True},
            {"number": license_obj.number + 2, "start": "11:10:00", "duration": 600, "manual_time": "yes"},
        ],
        "draft": True,
    }
    response = client.post(reverse("save_day_plan"), data=payload, content_type="application/json")
    assert response.status_code == 200

    stored = TagesPlan.objects.get(datum="2026-12-16").json_plan["items"]
    assert [item.get("manual_time") for item in stored] == [None, True, None]

    loaded = client.get("/api/day-plan/2026-12-16/").json()["items"]
    assert [item.get("manual_time") for item in loaded] == [None, True, None]

    response = client.post(
        reverse("planning_copy_plan"),
        data={"source_date": "2026-12-16", "target_date": "2026-12-17"},
        content_type="application/json",
    )
    assert response.status_code == 200
    copied = TagesPlan.objects.get(datum="2026-12-17").json_plan["items"]
    assert [item.get("manual_time") for item in copied] == [None, True, None]


@pytest.mark.django_db
def test__planung__old_plan_without_manual_flag_loads_unchanged(client, staff_user, license_obj):
    """Plans saved before the flag existed have no manual rows (all automatic)."""
    client.force_login(staff_user)
    TagesPlan.objects.create(
        datum="2026-12-18",
        json_plan={"items": [{"number": license_obj.number, "start": "10:00:00", "duration": 600}]},
    )

    loaded = client.get("/api/day-plan/2026-12-18/").json()["items"]
    assert "manual_time" not in loaded[0]


@pytest.mark.django_db
def test__planung__manual_time_flag_not_sent_to_playout(license_obj):
    """The flag is planning-only; the playout gets no manual_time (and no fixed)."""
    from datetime import date
    from planung.services.playout_import_service import _payload_rows
    from planung.services.playout_import_service import build_playout_schedule_payload

    payload = build_playout_schedule_payload(
        date(2026, 12, 16),
        [{"number": license_obj.number, "start": "18:00:00", "duration": 600, "manual_time": True}],
        draft=False, planned=True,
    )
    row = _payload_rows(payload)[0]
    assert "manual_time" not in row
    assert "fixed" not in row
