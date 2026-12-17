from datetime import date
from django.conf import settings
from planung.models import PlanungConfig
from planung.services import playout_import_service
from typing import Mapping
from unittest.mock import patch
import pytest


class FakePlayoutResponse:
    """Minimal response object for requests.post tests."""

    def __init__(self, payload: Mapping[str, object]):
        self.payload = payload

    def raise_for_status(self):
        """Fake a successful HTTP response."""

    def json(self):
        """Return the fake playout JSON response."""
        return self.payload


@pytest.mark.django_db
def test__playout_import_service__posts_items_by_filename():
    """Service posts metadata items to the configured playout import endpoint."""
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_import_timeout=7,
    )
    items = [
        {
            "filename": "clip01.mp4",
            "title": "Название сюжета",
        }
    ]
    with patch(
        "planung.services.playout_import_service.build_playout_import_items",
        return_value=items,
    ), patch(
        "planung.services.playout_import_service.requests.post",
        return_value=FakePlayoutResponse({"matched": 1, "unmatched": []}),
    ) as mocked_post:
        result = playout_import_service.send_playout_import([{"number": 1}])

    mocked_post.assert_called_once_with(
        "http://192.168.88.50/api/media/import",
        json={"items": [{"filename": "clip01.mp4", "title": "Название сюжета"}]},
        headers={"Content-Type": "application/json", "X-API-Key": "secret-key"},
        timeout=7,
    )
    assert result.configured is True
    assert result.sent == 1
    assert result.matched == 1
    assert result.unmatched == []
    assert result.error == ""


@pytest.mark.django_db
def test__playout_import_service__skips_when_not_configured():
    """Service reports skipped import when playout settings are absent."""
    PlanungConfig.objects.create()
    result = playout_import_service.send_playout_import([{"number": 1}])

    assert result.configured is False
    assert result.sent == 0
    assert result.matched is None
    assert result.unmatched == []
    assert result.error == ""


@pytest.mark.django_db
def test__playout_import_service__fetches_missing_media():
    """Service fetches playout files that are missing metadata."""
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_import_timeout=7,
        playout_missing_page_size=100,
    )
    payload = {
        "items": [
            {
                "id": 123,
                "filename": "clip01.mp4",
                "fs_path": "/srv/media/clip01.mp4",
                "duration_sec": 42.5,
                "file_size": 123456789,
                "status": "ok",
                "updated_at": "2026-05-28T12:00:00Z",
            }
        ],
        "total": 1,
        "page": 1,
        "page_size": 100,
    }
    with patch(
        "planung.services.playout_import_service.requests.get",
        return_value=FakePlayoutResponse(payload),
    ) as mocked_get:
        result = playout_import_service.fetch_playout_missing_media(page=1, page_size=100)

    mocked_get.assert_called_once_with(
        "http://192.168.88.50/api/media/import/missing",
        params={"page": 1, "page_size": 100},
        headers={"X-API-Key": "secret-key"},
        timeout=7,
    )
    assert result.configured is True
    assert result.items == payload["items"]
    assert result.total == 1
    assert result.page == 1
    assert result.page_size == 100
    assert result.error == ""


@pytest.mark.django_db
def test__playout_import_service__missing_media_skips_when_not_configured():
    """Missing metadata service skips when no API key or URL is configured."""
    PlanungConfig.objects.create()
    result = playout_import_service.fetch_playout_missing_media(page=1, page_size=100)

    assert result.configured is False
    assert result.items == []
    assert result.total == 0
    assert result.page == 1
    assert result.page_size == 100
    assert result.error == ""


@pytest.mark.django_db
def test__planung_config__creates_missing_media_periodic_task():
    """Planning config controls the periodic missing-metadata Celery task."""
    from django_celery_beat.models import IntervalSchedule
    from django_celery_beat.models import PeriodicTask

    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_missing_sync_enabled=True,
        playout_missing_sync_interval_minutes=15,
        playout_missing_page_size=100,
    )

    task = PeriodicTask.objects.get(task="planung.tasks.sync_playout_missing_media")
    assert task.enabled is True
    assert task.interval.every == 15
    assert task.interval.period == IntervalSchedule.MINUTES
    assert task.kwargs == '{"page_size": 100}'


class FakeScheduleResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def _block_payload(items):
    """Return a schedule payload with the day's block, as the builder makes it."""
    return {
        "date": "2026-05-29",
        "status": "planned",
        "blocks": [
            {
                "external_id": "oktools-plan-2026-05-29",
                "name": "OK-Tools 29.05.2026",
                "start": "08:00:00",
                "items": items,
            }
        ],
    }


@pytest.mark.django_db
def test__playout_schedule__sends_payload_when_configured():
    """Service sends schedule payload to configured playout schedule endpoint."""
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_import_timeout=7,
        playout_schedule_url="http://192.168.88.50/api/schedule/import/oktools",
    )
    plan_items = [{"number": 100, "start": "08:00", "duration": 1800, "title": "Morning Show"}]
    payload = _block_payload([
        {
            "position": 1,
            "start": "08:00:00",
            "duration_sec": 1800,
            "kind": "placeholder",
            "title": "Morning Show",
            "youth_protection": "0+",
        }
    ])
    with patch(
        "planung.services.playout_import_service.build_playout_schedule_payload",
        return_value=payload,
    ), patch(
        "planung.services.playout_import_service.requests.post",
        return_value=FakeScheduleResponse({
            "created": 1,
            "placeholders_created": 1,
            "rejected": 0,
            "items": [],
            "issues": [],
            "blocks": [
                {
                    "external_id": "oktools-plan-2026-05-29",
                    "block_id": 812,
                    "action": "created",
                    "start_datetime": "2026-05-29T08:00:00+02:00",
                    "end_datetime": "2026-05-29T08:30:00+02:00",
                }
            ],
        }),
    ) as mocked_post:
        result = playout_import_service.send_playout_schedule(
            plan_date=date(2026, 5, 29),
            plan_items=plan_items,
            draft=False,
            planned=True,
        )

    mocked_post.assert_called_once_with(
        "http://192.168.88.50/api/schedule/import/oktools",
        json=payload,
        headers={"Content-Type": "application/json", "X-API-Key": "secret-key"},
        timeout=7,
    )
    assert result.configured is True
    assert result.sent == 1
    assert result.created == 1
    assert result.rejected == 0
    assert result.issues == []
    assert result.error == ""
    assert result.blocks[0]["action"] == "created"
    assert result.blocks[0]["block_id"] == 812
    assert result.blocks[0]["action_label"]


@pytest.mark.django_db
def test__playout_schedule__builds_live_item_with_metadata(license):
    """Live schedule rows match the external playout import contract."""
    from licenses.models import YouthProtectionCategory

    license.is_live = True
    license.title = "Direkt Stadtrat"
    license.description = "Zasedanie city council"
    license.youth_protection_category = YouthProtectionCategory.NONE
    license.save(update_fields=["is_live", "title", "description", "youth_protection_category"])

    payload = playout_import_service.build_playout_schedule_payload(
        plan_date=date(2026, 9, 15),
        plan_items=[{"number": license.number, "start": "5:00", "duration": "01:00:00"}],
        draft=False,
        planned=True,
    )

    assert payload["date"] == "2026-09-15"
    assert "block_id" not in payload
    assert "items" not in payload
    item = payload["blocks"][0]["items"][0]
    assert item["position"] == 1
    assert item["start"] == "05:00:00"
    assert item["duration_sec"] == 3600
    assert item["kind"] == "live"
    assert item["media_id"] == str(license.number)
    assert item["is_live"] is True
    assert item["live_source_name"] == "Direkt Stadtrat"
    assert item["title"] == "Direkt Stadtrat"
    assert item["description"] == "Zasedanie city council"
    assert item["author"] == "john doe"
    assert item["language"] == settings.LANGUAGE_CODE.lower().split("-")[0]
    assert item["category"] == str(license.category.name)
    assert item["youth_protection"] == "0+"


@pytest.mark.django_db
def test__playout_schedule__builds_license_without_video_as_placeholder(license):
    """Licenses without an attached video are exported as playout placeholders."""
    from licenses.models import YouthProtectionCategory

    license.title = "Abendnachrichten"
    license.description = "Tagesueberblick"
    license.youth_protection_category = YouthProtectionCategory.FROM_12
    license.save(update_fields=["title", "description", "youth_protection_category"])

    payload = playout_import_service.build_playout_schedule_payload(
        plan_date=date(2026, 10, 2),
        plan_items=[
            {
                "number": license.number,
                "start": "19:00",
                "duration": "00:20:00",
                "placeholder_filename": "news_1900.mp4",
            }
        ],
        draft=False,
        planned=True,
    )

    item = payload["blocks"][0]["items"][0]
    assert item["position"] == 1
    assert item["start"] == "19:00:00"
    assert item["duration_sec"] == 1200
    assert item["kind"] == "placeholder"
    assert item["title"] == "Abendnachrichten"
    assert item["description"] == "Tagesueberblick"
    assert item["author"] == "john doe"
    assert item["language"] == settings.LANGUAGE_CODE.lower().split("-")[0]
    assert item["category"] == str(license.category.name)
    assert item["youth_protection"] == "12"
    assert item["placeholder_filename"] == "news_1900.mp4"
    assert item["media_id"] == str(license.number)
    assert "filename" not in item


@pytest.mark.django_db
def test__playout_schedule__unknown_number_keeps_media_id():
    """Rows whose number has no license still carry the number as media_id."""
    payload = playout_import_service.build_playout_schedule_payload(
        plan_date=date(2026, 10, 20),
        plan_items=[{"number": 987654, "start": "20:00", "duration": 600, "title": "X"}],
        draft=False,
        planned=True,
    )

    item = payload["blocks"][0]["items"][0]
    assert item["kind"] == "placeholder"
    assert item["media_id"] == "987654"


@pytest.mark.django_db
def test__playout_import__items_carry_media_id(license):
    """Metadata items carry the license number as media_id."""
    from types import SimpleNamespace

    video_file = SimpleNamespace(filename="clip.mp4", duration=None)
    item = playout_import_service._build_item(license, video_file)

    assert item is not None
    assert item["media_id"] == str(license.number)


@pytest.mark.django_db
def test__playout_schedule__returns_placeholders_created():
    """Service exposes placeholder count returned for live items without source."""
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_schedule_url="http://192.168.88.50/api/schedule/import/oktools",
    )

    with patch(
        "planung.services.playout_import_service.build_playout_schedule_payload",
        return_value={"date": "2026-09-15", "blocks": [{"items": [{"position": 1}]}]},
    ), patch(
        "planung.services.playout_import_service.requests.post",
        return_value=FakeScheduleResponse({"created": 0, "placeholders_created": 1}),
    ):
        result = playout_import_service.send_playout_schedule(
            plan_date=date(2026, 9, 15),
            plan_items=[{"number": 1}],
            draft=False,
            planned=True,
        )

    assert result.created == 0
    assert result.placeholders_created == 1


@pytest.mark.django_db
def test__playout_schedule__skips_when_not_configured():
    """Service reports skipped schedule when playout_schedule_url is absent."""
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
    )
    result = playout_import_service.send_playout_schedule(
        plan_date=date(2026, 5, 29),
        plan_items=[{"number": 1}],
        draft=False,
        planned=True,
    )

    assert result.configured is False
    assert result.sent == 0
    assert result.error == ""


@pytest.mark.django_db
def test__playout_schedule__handles_request_error():
    """Service handles connection errors gracefully."""
    from requests import RequestException

    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_schedule_url="http://192.168.88.50/api/schedule/import/oktools",
    )
    with patch(
        "planung.services.playout_import_service.build_playout_schedule_payload",
        return_value=_block_payload([{"position": 1}]),
    ), patch(
        "planung.services.playout_import_service.requests.post",
        side_effect=RequestException("Connection refused"),
    ):
        result = playout_import_service.send_playout_schedule(
            plan_date=date(2026, 5, 29),
            plan_items=[{"number": 1}],
            draft=False,
            planned=True,
        )

    assert result.configured is True
    assert result.sent == 1
    assert result.error != ""


@pytest.mark.django_db
def test__youth_protection_mapping():
    """Youth protection category values map to external labels."""
    from licenses.models import YouthProtectionCategory

    assert playout_import_service.YOUTH_PROTECTION_MAP[YouthProtectionCategory.NONE] == "0+"
    assert playout_import_service.YOUTH_PROTECTION_MAP[YouthProtectionCategory.FROM_12] == "12"
    assert playout_import_service.YOUTH_PROTECTION_MAP[YouthProtectionCategory.FROM_16] == "16"
    assert playout_import_service.YOUTH_PROTECTION_MAP[YouthProtectionCategory.FROM_18] == "18"


def _build_block(plan_items, plan_date=date(2026, 12, 20)):
    """Return the one block the payload builder makes for a day."""
    return playout_import_service.build_playout_schedule_payload(
        plan_date, plan_items, draft=False, planned=True,
    )["blocks"][0]


@pytest.mark.django_db
def test__playout_schedule__day_is_one_block_with_fixed_id_and_name():
    """The day plan goes as one block with a per-day id and name, from the first item on."""
    plan_items = [
        {"number": 900001, "start": "18:00:00", "duration": 1800, "title": "Morgen"},
        {"number": 900002, "start": "18:30:00", "duration": 900, "title": "Kultur"},
        {"number": 900003, "start": "18:50:00", "duration": 1200, "title": "Sport"},
    ]
    payload = playout_import_service.build_playout_schedule_payload(
        plan_date=date(2026, 12, 20), plan_items=plan_items, draft=False, planned=True,
    )

    assert set(payload) == {"date", "status", "blocks"}
    assert payload["date"] == "2026-12-20"
    assert payload["status"] == "planned"
    assert len(payload["blocks"]) == 1
    block = payload["blocks"][0]
    assert set(block) == {"external_id", "name", "start", "items"}
    assert block["external_id"] == "oktools-plan-2026-12-20"
    assert block["name"] == "OK-Tools 20.12.2026"
    # Starts with the first item, no end: the playout ends the block with the last item.
    assert block["start"] == "18:00:00"
    assert [item["start"] for item in block["items"]] == ["18:00:00", "18:30:00", "18:50:00"]
    assert [item["position"] for item in block["items"]] == [1, 2, 3]
    assert [item["media_id"] for item in block["items"]] == ["900001", "900002", "900003"]
    for item in block["items"]:
        assert "fixed" not in item
        assert "gap_before_sec" not in item


@pytest.mark.django_db
def test__playout_schedule__block_id_and_name_differ_per_day():
    """Another day gets another block id and name, the same day the same."""
    rows = [{"number": 900001, "start": "08:00", "duration": 60, "title": "A"}]
    first = _build_block(rows, date(2026, 12, 20))
    again = _build_block(rows, date(2026, 12, 20))
    other = _build_block(rows, date(2026, 12, 21))

    assert first["external_id"] == again["external_id"]
    assert first["external_id"] != other["external_id"]
    assert first["name"] != other["name"]


@pytest.mark.django_db
def test__playout_schedule__block_starts_with_earliest_item_even_out_of_order():
    """Unsorted rows: the block starts with the earliest one, never after it."""
    plan_items = [
        {"number": 900001, "start": "05:45:00", "duration": 600, "title": "B"},
        {"number": 900002, "start": "05:30:00", "duration": 600, "title": "A"},
        {"number": 900003, "start": "22:45:00", "duration": 1800, "title": "C"},
    ]
    assert _build_block(plan_items)["start"] == "05:30:00"


@pytest.mark.django_db
def test__playout_schedule__row_after_midnight_does_not_move_block_start():
    """A row at 00:15 after a 23:30 row is the next day, not the block start."""
    plan_items = [
        {"number": 900001, "start": "23:30:00", "duration": 2700, "title": "Nacht"},
        {"number": 900002, "start": "00:15:00", "duration": 1800, "title": "Danach"},
    ]
    block = _build_block(plan_items)

    assert block["start"] == "23:30:00"
    assert [item["start"] for item in block["items"]] == ["23:30:00", "00:15:00"]
    assert "end" not in block


@pytest.mark.django_db
def test__playout_schedule__empty_plan_sends_empty_block():
    """An empty day sends its block with no items, which removes it in the playout."""
    payload = playout_import_service.build_playout_schedule_payload(
        date(2026, 12, 20), [], False, True,
    )

    assert payload["blocks"] == [{
        "external_id": "oktools-plan-2026-12-20",
        "name": "OK-Tools 20.12.2026",
        "start": "00:00:00",
        "items": [],
    }]


@pytest.mark.django_db
def test__playout_schedule__empty_plan_is_posted():
    """The empty block is really sent; a playout without that block answers not_found."""
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_schedule_url="http://192.168.88.50/api/schedule/import/oktools",
    )
    with patch(
        "planung.services.playout_import_service.requests.post",
        return_value=FakeScheduleResponse({
            "created": 0, "placeholders_created": 0, "rejected": 0, "items": [], "issues": [],
            "blocks": [{"external_id": "oktools-plan-2026-12-20", "block_id": None, "action": "not_found"}],
        }),
    ) as mocked_post:
        result = playout_import_service.send_playout_schedule(
            plan_date=date(2026, 12, 20), plan_items=[], draft=False, planned=True,
        )

    mocked_post.assert_called_once()
    sent_json = mocked_post.call_args.kwargs["json"]
    assert sent_json["blocks"][0]["items"] == []
    assert result.sent == 0
    assert result.error == ""
    assert result.blocks[0]["action"] == "not_found"


@pytest.mark.django_db
def test__playout_schedule__row_without_start_follows_previous():
    """A row without time is sent without start, so it follows the previous row."""
    plan_items = [
        {"number": 900001, "start": "08:00", "duration": 600, "title": "A"},
        {"number": 900002, "start": "", "duration": 600, "title": "B"},
    ]
    block = _build_block(plan_items)

    assert block["start"] == "08:00:00"
    assert "start" not in block["items"][1]


@pytest.mark.django_db
def test__playout_schedule__rows_without_any_start_are_not_sent():
    """Rows exist but none has a time: nothing is sent, the result says why."""
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_schedule_url="http://192.168.88.50/api/schedule/import/oktools",
    )
    plan_items = [{"number": 900001, "start": "", "duration": 600, "title": "A"}]
    with patch("planung.services.playout_import_service.requests.post") as mocked_post:
        result = playout_import_service.send_playout_schedule(
            plan_date=date(2026, 12, 20), plan_items=plan_items, draft=False, planned=True,
        )

    mocked_post.assert_not_called()
    assert result.configured is True
    assert result.sent == 0
    assert "start time" in result.error


@pytest.mark.django_db
def test__playout_schedule__parses_issues_from_response():
    """Rows the playout did not take come back with reason and what was sent."""
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_schedule_url="http://192.168.88.50/api/schedule/import/oktools",
    )
    plan_items = [
        {"number": 900001, "start": "08:00", "duration": 600, "title": "Stadtrat"},
        {"number": 900002, "start": "09:00", "duration": 600, "title": "Spaetfilm"},
    ]
    response = {
        "created": 0,
        "placeholders_created": 0,
        "rejected": 2,
        "items": [],
        "issues": [
            {"position": 1, "filename": None, "reason": "overlap", "detail": "Kulturtipp 07:55"},
            {"position": 2, "filename": "x.mp4", "reason": "age_rating_violation", "detail": None},
        ],
        "blocks": [{"external_id": "oktools-plan-2026-12-20", "block_id": 5, "action": "updated"}],
    }
    with patch(
        "planung.services.playout_import_service.requests.post",
        return_value=FakeScheduleResponse(response),
    ):
        result = playout_import_service.send_playout_schedule(
            plan_date=date(2026, 12, 20), plan_items=plan_items, draft=False, planned=True,
        )

    assert result.rejected == 2
    assert [issue["reason"] for issue in result.issues] == ["overlap", "age_rating_violation"]
    first, second = result.issues
    assert first["position"] == 1
    assert first["title"] == "Stadtrat"
    assert first["media_id"] == "900001"
    assert first["start"] == "08:00:00"
    assert first["detail"] == "Kulturtipp 07:55"
    assert first["reason_label"] and first["reason_label"] != "overlap"
    assert second["title"] == "Spaetfilm"
    assert second["filename"] == "x.mp4"
    assert result.blocks[0]["action"] == "updated"


@pytest.mark.django_db
def test__playout_schedule__issue_labels_are_german():
    """Reasons are shown to the operator in German."""
    from django.utils import translation

    with translation.override("de"):
        issues = playout_import_service._parse_issues(
            {"issues": [{"position": 1, "reason": "overlap"}]}, [{"position": 1, "title": "A"}],
        )
    assert issues[0]["reason_label"] == "überschneidet sich mit einem anderen Beitrag im Playout"


@pytest.mark.django_db
def test__playout_schedule__accepts_old_unmatched_and_rejected_lists():
    """Older playouts answered with lists in unmatched/rejected; they still show up."""
    issues = playout_import_service._parse_issues(
        {
            "unmatched": [{"position": 1, "filename": "a.mp4"}],
            "rejected": [{"position": 2, "reason": "overlap"}],
        },
        [{"position": 1, "title": "A"}, {"position": 2, "title": "B"}],
    )

    assert [(i["position"], i["reason"], i["title"]) for i in issues] == [
        (1, "unmatched", "A"),
        (2, "overlap", "B"),
    ]
