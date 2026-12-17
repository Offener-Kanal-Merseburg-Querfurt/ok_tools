"""The calendar plans with the durations the playout gets (one source)."""

from datetime import date
from datetime import timedelta
from django.utils import translation
from licenses.models import License
from licenses.models import default_category
from planung.models import PlanungConfig
from planung.models import TagesPlan
from planung.services import playout_import_service
from unittest.mock import patch
import pytest

PLAN_DATE = date(2026, 12, 28)


@pytest.fixture
def staff_user(user):
    """Staff user for the admin-protected endpoints."""
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    return user


def _license(profile, title, minutes):
    return License.objects.create(
        profile=profile,
        category=default_category(),
        title=title,
        subtitle="",
        description="",
        duration=timedelta(minutes=minutes),
        further_persons="",
        suggested_date=None,
        repetitions_allowed=True,
        media_authority_exchange_allowed=True,
        youth_protection_necessary=False,
        store_in_ok_media_library=True,
    )


def _video(number, filename, seconds):
    from media_files.models import StorageLocation
    from media_files.models import VideoFile

    storage, _ = StorageLocation.objects.get_or_create(
        name="Test Playout", defaults={"storage_type": "PLAYOUT", "path": "/mnt/playout/"},
    )
    return VideoFile.objects.create(
        number=number, filename=filename, file_path=filename, storage_location=storage,
        duration=timedelta(seconds=seconds),
    )


@pytest.fixture
def cafe_day(staff_user):
    """28.12.2026: CaFe 04 saved with the original file (19:29), then a longer _v1 (19:43)."""
    profile = staff_user.profile
    profile.verified = True
    profile.save()
    cafe = _license(profile, "CaFe 04", 20)
    market = _license(profile, "Weihnachtsmarkt - Interviews", 10)
    _video(cafe.number, f"{cafe.number}_CaFe_04_HoMe_in_Love.mp4", 1169)
    _video(market.number, f"{market.number}_Weihnachtsmarkt.mp4", 600)
    TagesPlan.objects.create(datum=PLAN_DATE, json_plan={"items": [
        {"number": cafe.number, "start": "18:40:35", "duration": 1169, "title": "CaFe 04"},
        {"number": market.number, "start": "19:00:04", "duration": 600,
         "title": "Weihnachtsmarkt - Interviews", "manual_time": True},
    ], "draft": False, "planned": True})
    # Rendered later with intro and outro: the newest file goes to the playout.
    _video(cafe.number, f"2026_KW_53/{cafe.number}_CaFe_04_HoMe_in_Love_v1.mp4", 1183.4)
    return cafe, market


def _configure():
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_schedule_url="http://192.168.88.50/api/schedule/import/oktools",
    )


def _plan_items():
    return TagesPlan.objects.get(datum=PLAN_DATE).json_plan["items"]


@pytest.mark.django_db
def test__day_plan__shows_the_duration_the_playout_gets_and_marks_the_change(client, staff_user, cafe_day):
    """After a longer file appeared, the day plan has its duration and says so."""
    cafe, market = cafe_day
    client.force_login(staff_user)

    items = client.get(f"/api/day-plan/{PLAN_DATE.isoformat()}/").json()["items"]

    assert items[0]["duration"] == 1183
    assert items[0]["duration_changed"] == {
        "saved": 1169, "actual": 1183,
        "filename": f"2026_KW_53/{cafe.number}_CaFe_04_HoMe_in_Love_v1.mp4",
    }
    assert items[1]["duration"] == 600
    assert "duration_changed" not in items[1]
    # Same duration as in the schedule sent to the playout.
    rows = playout_import_service.build_playout_schedule_items(_plan_items())
    assert [row["duration_sec"] for row in rows] == [1183, 600]


@pytest.mark.django_db
def test__day_plan__manual_primary_file_decides_like_the_playout(client, staff_user, cafe_day):
    """A version marked as primary by hand is the one planned with, as sent."""
    from media_files.models import VideoFile

    cafe, _ = cafe_day
    VideoFile.objects.get(filename=f"{cafe.number}_CaFe_04_HoMe_in_Love.mp4").set_as_primary()
    client.force_login(staff_user)

    items = client.get(f"/api/day-plan/{PLAN_DATE.isoformat()}/").json()["items"]
    assert items[0]["duration"] == 1169
    assert "duration_changed" not in items[0]


@pytest.mark.django_db
def test__day_plan__without_file_the_duration_stays_as_before(client, staff_user):
    """A number without video file keeps the license duration and gets no mark."""
    profile = staff_user.profile
    profile.verified = True
    profile.save()
    lic = _license(profile, "Ohne Datei", 15)
    TagesPlan.objects.create(datum=PLAN_DATE, json_plan={"items": [
        {"number": lic.number, "start": "18:00:00", "duration": 800},
    ]})
    client.force_login(staff_user)

    item = client.get(f"/api/day-plan/{PLAN_DATE.isoformat()}/").json()["items"][0]
    assert item["duration"] == 900
    assert "duration_changed" not in item


@pytest.mark.django_db
def test__send_schedule__overlap_with_the_sent_durations_blocks_the_day(cafe_day):
    """The file is longer than planned and runs into the next item: nothing is sent."""
    cafe, market = cafe_day
    _configure()
    with patch("planung.services.playout_import_service.requests.post") as mocked_post:
        result = playout_import_service.send_playout_schedule(
            plan_date=PLAN_DATE, plan_items=_plan_items(), draft=False, planned=True,
        )

    mocked_post.assert_not_called()
    assert result.sent == 0
    assert result.error
    assert result.overlaps == [
        f"Not sent: CaFe 04 (No. {cafe.number}), 18:40:35–19:00:18, overlaps "
        f"Weihnachtsmarkt - Interviews (No. {market.number}) from 19:00:04"
        " – the file is longer than in the plan (19:43 instead of 19:29)."
    ]


@pytest.mark.django_db
def test__send_schedule__overlap_message_in_german(cafe_day):
    """The operator reads the reason in German."""
    cafe, market = cafe_day
    _configure()
    with patch("planung.services.playout_import_service.requests.post"), translation.override("de"):
        result = playout_import_service.send_playout_schedule(
            plan_date=PLAN_DATE, plan_items=_plan_items(), draft=False, planned=True,
        )

    assert result.overlaps == [
        f"Nicht gesendet: CaFe 04 (Nr. {cafe.number}), 18:40:35–19:00:18, überschneidet sich mit "
        f"Weihnachtsmarkt - Interviews (Nr. {market.number}) ab 19:00:04"
        " – die Datei ist länger als im Plan (19:43 statt 19:29)."
    ]


@pytest.mark.django_db
def test__send_schedule__plain_overlap_without_longer_file(staff_user):
    """Two planned items that overlap anyway are named without the file remark."""
    _configure()
    items = [
        {"number": 900001, "start": "10:00:00", "duration": 600, "title": "Eins"},
        {"number": 900002, "start": "10:05:00", "duration": 600, "title": "Zwei"},
    ]
    with patch("planung.services.playout_import_service.requests.post") as mocked_post:
        result = playout_import_service.send_playout_schedule(
            plan_date=PLAN_DATE, plan_items=items, draft=False, planned=True,
        )

    mocked_post.assert_not_called()
    assert result.overlaps == [
        "Not sent: Eins (No. 900001), 10:00:00–10:10:00, overlaps Zwei (No. 900002) from 10:05:00."
    ]


@pytest.mark.django_db
def test__send_schedule__half_second_is_no_overlap(staff_user):
    """Up to 0.5 s is rounding; the day is sent."""
    _configure()
    items = [
        {"number": 900001, "start": "10:00:00", "duration": 600, "title": "Eins"},
        {"number": 900002, "start": "10:10:00", "duration": 600, "title": "Zwei"},
    ]
    schedule = playout_import_service.build_playout_schedule(PLAN_DATE, items, draft=False, planned=True)
    assert schedule.overlaps == []


@pytest.mark.django_db
def test__send_schedule__without_overlap_is_sent_as_before(cafe_day):
    """With the next item after the longer file the day goes out."""
    _configure()
    items = _plan_items()
    items[1]["start"] = "19:00:30"
    response = type("Response", (), {
        "raise_for_status": lambda self: None,
        "json": lambda self: {"created": 2, "rejected": 0, "issues": [], "blocks": []},
    })()
    with patch("planung.services.playout_import_service.requests.post", return_value=response) as mocked_post:
        result = playout_import_service.send_playout_schedule(
            plan_date=PLAN_DATE, plan_items=items, draft=False, planned=True,
        )

    mocked_post.assert_called_once()
    assert result.overlaps == []
    assert result.sent == 2
    assert result.error == ""


@pytest.mark.django_db
def test__send_schedule_view__returns_the_overlaps(client, staff_user, cafe_day):
    """The day plan's button gets the reason to show below the list."""
    _configure()
    client.force_login(staff_user)
    with patch("planung.services.playout_import_service.requests.post") as mocked_post:
        response = client.post(
            "/api/planning/playout/schedule/", data={"date": PLAN_DATE.isoformat()},
            content_type="application/json",
        )

    mocked_post.assert_not_called()
    body = response.json()
    assert body["error"]
    assert len(body["overlaps"]) == 1
    assert "19:00:18" in body["overlaps"][0]


@pytest.mark.django_db
def test__week_stats__count_the_actual_durations(cafe_day):
    """The week's broadcast time counts the file the playout gets."""
    from planung.views import compute_week_stats

    stats = compute_week_stats(date(2026, 12, 28), 1)[0]
    assert stats["total_seconds"] == 1183 + 600
