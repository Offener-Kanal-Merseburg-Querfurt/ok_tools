"""Check, send and export the day plans of a period."""

from datetime import date
from planung.models import PlanungConfig
from planung.models import TagesPlan
from planung.services import period_service
from planung.services.playout_import_service import PlayoutImportResult
from planung.services.playout_import_service import PlayoutScheduleResult
from unittest.mock import patch
import json
import pytest

MONDAY = date(2026, 12, 21)


@pytest.fixture
def staff_user(user):
    """Staff user for the admin-protected endpoints."""
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    return user


def _row(number, start, duration, title):
    return {"number": number, "start": start, "duration": duration, "title": title}


@pytest.fixture
def week():
    """Mo planned, Di empty plan, Mi no plan, Do overlapping items, Fr planned."""
    TagesPlan.objects.create(datum=date(2026, 12, 21), json_plan={
        "items": [_row(900001, "18:00:00", 600, "Eins")], "planned": True})
    TagesPlan.objects.create(datum=date(2026, 12, 22), json_plan={"items": []})
    TagesPlan.objects.create(datum=date(2026, 12, 24), json_plan={"items": [
        _row(900002, "18:00:00", 600, "Lang"), _row(900003, "18:05:00", 600, "Kurz"),
    ]})
    TagesPlan.objects.create(datum=date(2026, 12, 25), json_plan={
        "items": [_row(900004, "19:00:00", 600, "Fünf")], "planned": True})


def _days(first=date(2026, 12, 21), last=date(2026, 12, 25)):
    return period_service.parse_period(first, last)


def _ok_schedule(**kwargs):
    return PlayoutScheduleResult(configured=True, sent=1, created=1, error="", rejected=0, **kwargs)


def test__period__is_checked():
    """The end must not be before the start; at most 62 days."""
    assert len(period_service.parse_period(MONDAY, MONDAY)) == 1
    assert len(period_service.parse_period(date(2026, 12, 1), date(2027, 1, 31))) == 62
    with pytest.raises(period_service.PeriodError):
        period_service.parse_period(date(2026, 12, 1), date(2027, 2, 1))
    with pytest.raises(period_service.PeriodError):
        period_service.parse_period(MONDAY, date(2026, 12, 20))


@pytest.mark.django_db
def test__period_check__statuses_without_sending(week):
    """Dry run: ready, skipped (empty or no plan) and overlap; nothing goes out."""
    with patch("planung.services.playout_import_service.requests.post") as mocked_post:
        days = period_service.check_period(_days())

    mocked_post.assert_not_called()
    assert [(d["label"], d["status"], d["items"]) for d in days] == [
        ("Mo 21.12.2026", "ok", 1),
        ("Di 22.12.2026", "skipped", 0),
        ("Mi 23.12.2026", "skipped", 0),
        ("Do 24.12.2026", "overlap", 2),
        ("Fr 25.12.2026", "ok", 1),
    ]
    assert days[1]["status_label"] == "empty plan, skipped"
    assert days[2]["status_label"] == "no plan, skipped"
    assert days[3]["messages"][0].startswith("Not sent: Lang (No. 900002), 18:00:00–18:10:00, overlaps Kurz")
    assert days[0]["blocks"] == [{"name": "Sendeblock Mo 21.12.2026", "items": 1}]


@pytest.mark.django_db
def test__period_send__uses_the_day_services_and_skips_empty_days(week):
    """Every day with a plan goes through the day plan's services; empty days do not."""
    with patch(
        "planung.services.playout_import_service.send_playout_schedule", return_value=_ok_schedule(),
    ) as schedule, patch(
        "planung.services.playout_import_service.send_playout_import",
        return_value=PlayoutImportResult(configured=True, sent=1, matched=1, unmatched=[], error=""),
    ) as metadata:
        results = period_service.send_period(_days(), ["metadata", "schedule"])

    sent_days = [call.kwargs["plan_date"] for call in schedule.call_args_list]
    assert sent_days == [date(2026, 12, 21), date(2026, 12, 24), date(2026, 12, 25)]
    assert metadata.call_count == 3
    assert schedule.call_args_list[0].kwargs["planned"] is True
    assert [r["status"] for r in results] == ["sent", "skipped", "skipped", "sent", "sent"]
    assert results[0]["schedule"]["created"] == 1


@pytest.mark.django_db
def test__period_send__overlap_day_is_refused_by_the_day_service(week):
    """The overlapping day is not sent: the day service refuses it, the others go out."""
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_schedule_url="http://192.168.88.50/api/schedule/import/oktools",
    )
    response = type("Response", (), {
        "raise_for_status": lambda self: None,
        "json": lambda self: {"created": 1, "rejected": 0, "issues": [], "blocks": []},
    })()
    with patch("planung.services.playout_import_service.requests.post", return_value=response) as mocked_post:
        results = period_service.send_period(_days(), ["schedule"])

    assert [call.kwargs["json"]["date"] for call in mocked_post.call_args_list] == ["2026-12-21", "2026-12-25"]
    assert results[3]["status"] == "failed"
    assert results[3]["schedule"]["overlaps"]


@pytest.mark.django_db
def test__period_send__a_failing_day_does_not_stop_the_others(week):
    """A network error or exception on one day is reported; the next days still go out."""
    def flaky(plan_date, **kwargs):
        if plan_date == date(2026, 12, 21):
            raise ConnectionError("playout unreachable")
        if plan_date == date(2026, 12, 24):
            return PlayoutScheduleResult(configured=True, sent=2, created=None, error="timeout")
        return _ok_schedule()

    with patch("planung.services.playout_import_service.send_playout_schedule", side_effect=flaky) as schedule:
        results = period_service.send_period(_days(), ["schedule"])

    assert schedule.call_count == 3
    assert [r["status"] for r in results] == ["failed", "skipped", "skipped", "failed", "sent"]
    assert results[0]["schedule"]["error"] == "playout unreachable"
    assert results[3]["schedule"]["error"] == "timeout"


@pytest.mark.django_db
def test__period_views__check_send_day_export(client, staff_user, week):
    """The calendar's dialog: check, send one day at a time, download the JSON."""
    client.force_login(staff_user)

    check = client.get("/api/planning/period/check/?from=2026-12-21&to=2026-12-25").json()
    assert [d["status"] for d in check["days"]] == ["ok", "skipped", "skipped", "overlap", "ok"]

    with patch("planung.services.playout_import_service.send_playout_schedule", return_value=_ok_schedule()):
        sent = client.post(
            "/api/planning/period/send-day/",
            data=json.dumps({"date": "2026-12-21", "actions": ["schedule"]}),
            content_type="application/json",
        ).json()
        skipped = client.post(
            "/api/planning/period/send-day/",
            data=json.dumps({"date": "2026-12-22", "actions": ["schedule"]}),
            content_type="application/json",
        ).json()
    assert sent["status"] == "sent"
    assert sent["schedule"]["created"] == 1
    assert skipped["status"] == "skipped"

    response = client.get("/api/planning/period/export/?from=2026-12-21&to=2026-12-25")
    assert response["Content-Disposition"] == 'attachment; filename="tagesplaene_2026-12-21_2026-12-25.json"'
    export = json.loads(response.content)
    assert (export["from"], export["to"]) == ("2026-12-21", "2026-12-25")
    assert [d["date"] for d in export["days"]] == ["2026-12-21", "2026-12-22", "2026-12-24", "2026-12-25"]
    day = client.get("/api/day-plan/2026-12-21/export/").json()
    assert export["days"][0] == day


@pytest.mark.django_db
def test__period_views__bad_period_and_permissions(client, staff_user, user):
    """Too long a period is refused; only staff may use it, like the day buttons."""
    client.force_login(staff_user)
    response = client.get("/api/planning/period/check/?from=2026-12-01&to=2027-03-01")
    assert response.status_code == 400
    assert "62" in response.json()["error"]
    response = client.post(
        "/api/planning/period/send-day/", data=json.dumps({"date": "2026-12-21", "actions": []}),
        content_type="application/json",
    )
    assert response.status_code == 400

    client.logout()
    staff_user.is_staff = False
    staff_user.save(update_fields=["is_staff"])
    client.force_login(staff_user)
    response = client.get("/api/planning/period/check/?from=2026-12-21&to=2026-12-25")
    assert response.status_code == 302


@pytest.mark.django_db
def test__calendar__has_the_period_button(admin_client):
    """The calendar weeks page offers the period dialog."""
    html = admin_client.get("/admin/planung/tagesplan/calendar-weeks/").content.decode()
    assert 'id="periodSendOpenBtn"' in html
    assert 'id="periodSendModal"' in html
    assert "planung/js/period_send.js" in html
