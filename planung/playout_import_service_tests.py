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
    """Return a schedule with the day's block, as the builder makes it."""
    return playout_import_service.PlayoutSchedule(payload={
        "date": "2026-05-29",
        "status": "planned",
        "blocks": [
            {
                "external_id": "oktools-plan-2026-05-29-sendeblock",
                "name": "Sendeblock Fr 29.05.2026",
                "start": "06:00:00",
                "end": "23:00:00",
                "items": items,
            }
        ],
    })


def _rows(payload):
    """Return every row of a payload, in blocks and outside them."""
    return playout_import_service._payload_rows(payload)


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
    schedule = _block_payload([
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
        "planung.services.playout_import_service.build_playout_schedule",
        return_value=schedule,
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
                    "external_id": "oktools-plan-2026-05-29-sendeblock",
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
        json=schedule.payload,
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
    item = _rows(payload)[0]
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

    item = _rows(payload)[0]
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

    item = _rows(payload)[0]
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
        "planung.services.playout_import_service.build_playout_schedule",
        return_value=playout_import_service.PlayoutSchedule(
            payload={"date": "2026-09-15", "blocks": [{"items": [{"position": 1}]}]},
        ),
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
        "planung.services.playout_import_service.build_playout_schedule",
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


def _org_broadcast(start="06:00", end="23:00"):
    """Patch the organization's broadcast start and end (the default block)."""
    return patch.multiple(
        "registration.organization_config",
        get_broadcast_start=lambda: start,
        get_broadcast_end=lambda: end,
    )


def _make_blocks(*specs):
    """Create broadcast blocks from (name, start, end) tuples."""
    from planung.models import BroadcastBlock

    config = PlanungConfig.get_config()
    return [
        BroadcastBlock.objects.create(config=config, name=name, start=start, end=end)
        for name, start, end in specs
    ]


def _payload(plan_items, plan_date=date(2026, 12, 20)):
    """Return the payload the builder makes for a day."""
    return playout_import_service.build_playout_schedule_payload(
        plan_date, plan_items, draft=False, planned=True,
    )


def _row(number, start, duration, title="X"):
    """Return a plan row."""
    return {"number": number, "start": start, "duration": duration, "title": title}


@pytest.mark.django_db
def test__playout_schedule__without_blocks_the_day_has_one_default_block():
    """No blocks configured: one block from the organization's broadcast start to end."""
    with _org_broadcast("06:00", "23:00"):
        payload = _payload([_row(900001, "18:00", 1800)])

    assert set(payload) == {"date", "status", "blocks"}
    assert payload["blocks"] == [{
        "external_id": "oktools-plan-2026-12-20-sendeblock",
        "name": "Sendeblock So 20.12.2026",
        "start": "06:00:00",
        "color": "#0891b2",
        "end": "23:00:00",
        "items": payload["blocks"][0]["items"],
    }]
    item = payload["blocks"][0]["items"][0]
    assert item["start"] == "18:00:00"
    assert "fixed" not in item
    assert "gap_before_sec" not in item


@pytest.mark.django_db
def test__playout_schedule__items_go_to_the_block_their_start_lies_in():
    """Two blocks: each item goes to its block, windows exactly as configured."""
    _make_blocks(("Abendblock", "18:00", "22:00"), ("Tagesblock", "10:00", "14:00"))
    payload = _payload([
        _row(900001, "10:00", 1800, "Stadtrat"),
        _row(900002, "10:35", 900, "Kultur"),
        _row(900003, "19:00", 3600, "Sport"),
    ])

    day, evening = payload["blocks"]
    assert (day["external_id"], day["name"], day["start"], day["end"]) == (
        "oktools-plan-2026-12-20-tagesblock", "Tagesblock So 20.12.2026", "10:00:00", "14:00:00",
    )
    assert (evening["external_id"], evening["name"], evening["start"], evening["end"]) == (
        "oktools-plan-2026-12-20-abendblock", "Abendblock So 20.12.2026", "18:00:00", "22:00:00",
    )
    assert [(i["position"], i["start"]) for i in day["items"]] == [(1, "10:00:00"), (2, "10:35:00")]
    assert [(i["position"], i["start"]) for i in evening["items"]] == [(3, "19:00:00")]
    assert "items" not in payload


@pytest.mark.django_db
def test__playout_schedule__block_id_and_name_differ_per_day():
    """Another day gets another block id and name, the same day the same."""
    _make_blocks(("Tagesblock", "10:00", "14:00"))
    rows = [_row(900001, "10:00", 60)]
    first = _payload(rows, date(2026, 12, 20))["blocks"][0]
    again = _payload(rows, date(2026, 12, 20))["blocks"][0]
    other = _payload(rows, date(2026, 12, 21))["blocks"][0]

    assert first["external_id"] == again["external_id"]
    assert first["external_id"] != other["external_id"]
    assert first["name"] != other["name"]


@pytest.mark.django_db
def test__playout_schedule__items_outside_every_block_go_flat():
    """An item that starts in no block is sent outside the blocks, with its start."""
    _make_blocks(("Tagesblock", "10:00", "14:00"), ("Abendblock", "18:00", "22:00"))
    payload = _payload([
        _row(900001, "09:00", 600, "Frueh"),
        _row(900002, "10:00", 600, "Im Block"),
        _row(900003, "15:00", 600, "Pause"),
    ])

    assert [(i["position"], i["start"]) for i in payload["items"]] == [(1, "09:00:00"), (3, "15:00:00")]
    day, evening = payload["blocks"]
    # The windows stay as configured; nothing is widened for the outside items.
    assert (day["start"], day["end"]) == ("10:00:00", "14:00:00")
    assert [i["position"] for i in day["items"]] == [2]
    assert evening["items"] == []


@pytest.mark.django_db
def test__playout_schedule__item_running_past_block_end_stays_in_block():
    """An item that starts inside a block but ends after it stays in the block."""
    _make_blocks(("Tagesblock", "10:00", "14:00"))
    payload = _payload([_row(900001, "13:30", 3600)])

    block = payload["blocks"][0]
    assert block["end"] == "14:00:00"
    assert [i["start"] for i in block["items"]] == ["13:30:00"]
    assert "items" not in payload


@pytest.mark.django_db
def test__playout_schedule__empty_block_is_sent_with_no_items():
    """A block without items that day is sent empty, which removes it in the playout."""
    _make_blocks(("Tagesblock", "10:00", "14:00"), ("Abendblock", "18:00", "22:00"))
    payload = _payload([_row(900001, "10:00", 600)])

    assert payload["blocks"][1] == {
        "external_id": "oktools-plan-2026-12-20-abendblock",
        "name": "Abendblock So 20.12.2026",
        "start": "18:00:00",
        "color": "#0891b2",
        "end": "22:00:00",
        "items": [],
    }


@pytest.mark.django_db
def test__playout_schedule__empty_plan_sends_every_block_empty():
    """An empty day sends all its blocks without items."""
    _make_blocks(("Tagesblock", "10:00", "14:00"), ("Abendblock", "18:00", "22:00"))
    payload = _payload([])

    assert [block["items"] for block in payload["blocks"]] == [[], []]
    assert "items" not in payload


@pytest.mark.django_db
def test__playout_schedule__block_past_midnight():
    """A block 22:00-02:00 takes the items after midnight at the end of the plan."""
    _make_blocks(("Nachtblock", "22:00", "02:00"))
    payload = _payload([
        _row(900001, "23:00", 3600),
        _row(900002, "00:30", 1800),
        _row(900003, "02:30", 600),
    ])

    block = payload["blocks"][0]
    assert (block["start"], block["end"]) == ("22:00:00", "02:00:00")
    assert [i["start"] for i in block["items"]] == ["23:00:00", "00:30:00"]
    assert [i["start"] for i in payload["items"]] == ["02:30:00"]


@pytest.mark.django_db
def test__playout_schedule__whole_day_block_sends_its_length():
    """A block whose end equals its start is a whole day: sent with its length."""
    _make_blocks(("Ganzer Tag", "06:00", "06:00"))
    block = _payload([])["blocks"][0]

    assert block["start"] == "06:00:00"
    assert block["planned_duration_sec"] == 86400
    assert "end" not in block


@pytest.mark.django_db
def test__playout_schedule__row_without_start_follows_previous_in_block():
    """A row without time after a row in a block follows it there, without start."""
    _make_blocks(("Tagesblock", "10:00", "14:00"))
    payload = _payload([_row(900001, "10:00", 600), _row(900002, "", 600)])

    items = payload["blocks"][0]["items"]
    assert [i["position"] for i in items] == [1, 2]
    assert "start" not in items[1]


@pytest.mark.django_db
def test__playout_schedule__row_without_start_outside_blocks_is_not_sent():
    """A row without time and without block cannot be sent; the result lists it."""
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_schedule_url="http://192.168.88.50/api/schedule/import/oktools",
    )
    _make_blocks(("Tagesblock", "10:00", "14:00"))
    plan_items = [_row(900001, "08:00", 600, "Frueh"), _row(900002, "", 600, "Ohne Zeit")]
    with patch(
        "planung.services.playout_import_service.requests.post",
        return_value=FakeScheduleResponse({"created": 1, "rejected": 0, "issues": [], "blocks": []}),
    ) as mocked_post:
        result = playout_import_service.send_playout_schedule(
            plan_date=date(2026, 12, 20), plan_items=plan_items, draft=False, planned=True,
        )

    sent = mocked_post.call_args.kwargs["json"]
    assert [i["position"] for i in sent["items"]] == [1]
    assert sent["blocks"][0]["items"] == []
    assert result.sent == 1
    assert result.rejected == 1
    assert [(i["position"], i["reason"], i["title"]) for i in result.issues] == [
        (2, "missing_start", "Ohne Zeit"),
    ]


@pytest.mark.django_db
def test__playout_schedule__empty_plan_is_posted():
    """The empty block is really sent; a playout without that block answers not_found."""
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_schedule_url="http://192.168.88.50/api/schedule/import/oktools",
    )
    with _org_broadcast(), patch(
        "planung.services.playout_import_service.requests.post",
        return_value=FakeScheduleResponse({
            "created": 0, "placeholders_created": 0, "rejected": 0, "items": [], "issues": [],
            "blocks": [{"external_id": "oktools-plan-2026-12-20-sendeblock", "block_id": None,
                        "action": "not_found"}],
        }),
    ) as mocked_post:
        result = playout_import_service.send_playout_schedule(
            plan_date=date(2026, 12, 20), plan_items=[], draft=False, planned=True,
        )

    mocked_post.assert_called_once()
    assert mocked_post.call_args.kwargs["json"]["blocks"][0]["items"] == []
    assert result.sent == 0
    assert result.error == ""
    assert result.blocks[0]["action"] == "not_found"


@pytest.mark.django_db
def test__broadcast_block__key_is_stable_and_unique():
    """The key is set once from the name and survives a rename; names may repeat."""
    from planung.models import BroadcastBlock

    first, second = _make_blocks(("Abend Block", "18:00", "20:00"), ("Abend Block", "20:00", "22:00"))
    assert (first.key, second.key) == ("abend-block", "abend-block-2")

    first.name = "Spätprogramm"
    first.save()
    assert BroadcastBlock.objects.get(pk=first.pk).key == "abend-block"


def test__broadcast_blocks__overlap_validation():
    """Blocks may touch but not overlap, also across midnight."""
    from planung.services.broadcast_blocks import make_block
    from planung.services.broadcast_blocks import overlapping_names

    def pairs(*specs):
        return overlapping_names([make_block("", name, start, end) for name, start, end in specs])

    assert pairs(("A", "10:00", "14:00"), ("B", "14:00", "18:00")) == []
    assert pairs(("A", "10:00", "14:00"), ("B", "13:00", "15:00")) == [("A", "B")]
    assert pairs(("A", "22:00", "02:00"), ("B", "01:00", "03:00")) == [("A", "B")]
    assert pairs(("A", "22:00", "02:00"), ("B", "02:00", "06:00")) == []
    assert pairs(("A", "06:00", "06:00"), ("B", "10:00", "11:00")) == [("A", "B")]


@pytest.mark.django_db
def test__broadcast_blocks__admin_formset_refuses_overlap():
    """The planning settings refuse to save overlapping blocks."""
    from django.forms.models import inlineformset_factory
    from planung.admin import BroadcastBlockFormSet
    from planung.models import BroadcastBlock

    FormSet = inlineformset_factory(
        PlanungConfig, BroadcastBlock, formset=BroadcastBlockFormSet,
        fields=("name", "start", "end"), extra=0, can_delete=True,
    )
    data = {
        "broadcast_blocks-TOTAL_FORMS": "2",
        "broadcast_blocks-INITIAL_FORMS": "0",
        "broadcast_blocks-0-name": "Tag",
        "broadcast_blocks-0-start": "10:00",
        "broadcast_blocks-0-end": "14:00",
        "broadcast_blocks-1-name": "Mittag",
        "broadcast_blocks-1-start": "13:00",
        "broadcast_blocks-1-end": "15:00",
    }
    formset = FormSet(data, instance=PlanungConfig.get_config(), prefix="broadcast_blocks")
    assert not formset.is_valid()
    assert "overlap" in " ".join(formset.non_form_errors())

    data["broadcast_blocks-1-start"] = "14:00"
    formset = FormSet(data, instance=PlanungConfig.get_config(), prefix="broadcast_blocks")
    assert formset.is_valid(), formset.errors


@pytest.mark.django_db
def test__playout_schedule__parses_issues_from_response():
    """Rows the playout did not take come back with reason and what was sent."""
    PlanungConfig.objects.create(
        playout_import_url="http://192.168.88.50/api/media/import",
        playout_import_api_key="secret-key",
        playout_schedule_url="http://192.168.88.50/api/schedule/import/oktools",
    )
    _make_blocks(("Tagesblock", "06:00", "23:00"))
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
        "blocks": [{"external_id": "oktools-plan-2026-12-20-tagesblock", "block_id": 5, "action": "updated"}],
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


@pytest.mark.django_db
def test__playout_schedule__rejected_block_is_reported():
    """Ondea takes a block whole or not at all; a rejected block is labelled as unchanged."""
    from django.utils import translation

    with translation.override("de"):
        blocks = playout_import_service._parse_blocks({"blocks": [
            {"external_id": "oktools-plan-2026-12-20-tagesblock", "block_id": 812, "action": "rejected"},
            {"external_id": "oktools-plan-2026-12-20-abendblock", "block_id": 813, "action": "updated"},
        ]})

    assert [(b["action"], b["block_id"]) for b in blocks] == [("rejected", 812), ("updated", 813)]
    assert blocks[0]["action_label"] == "Block nicht übernommen, bleibt unverändert"


@pytest.mark.django_db
@pytest.mark.parametrize("plan_date, weekday, color", [
    (date(2026, 12, 14), "Mo", "#2563eb"),
    (date(2026, 12, 15), "Di", "#dc2626"),
    (date(2026, 12, 16), "Mi", "#16a34a"),
    (date(2026, 12, 17), "Do", "#ea580c"),
    (date(2026, 12, 18), "Fr", "#9333ea"),
    (date(2026, 12, 19), "Sa", "#ca8a04"),
    (date(2026, 12, 20), "So", "#0891b2"),
])
def test__playout_schedule__block_name_and_colour_follow_the_weekday(plan_date, weekday, color):
    """Every block of a day has the German weekday in its name and the weekday's colour."""
    _make_blocks(("Prime 18-20", "18:00", "20:00"), ("Tagesblock", "10:00", "14:00"))
    payload = _payload([_row(900001, "18:00", 600)], plan_date=plan_date)

    names = [block["name"] for block in payload["blocks"]]
    assert names == [
        f"Tagesblock {weekday} {plan_date:%d.%m.%Y}",
        f"Prime 18-20 {weekday} {plan_date:%d.%m.%Y}",
    ]
    assert [block["color"] for block in payload["blocks"]] == [color, color]
    assert payload["blocks"][0]["external_id"] == f"oktools-plan-{plan_date.isoformat()}-tagesblock"


@pytest.mark.django_db
def test__playout_schedule__default_block_has_weekday_name_and_colour():
    """The virtual Sendeblock is named and coloured like a configured block."""
    with _org_broadcast("06:00", "23:00"):
        payload = _payload([], plan_date=date(2026, 12, 17))

    assert payload["blocks"][0]["name"] == "Sendeblock Do 17.12.2026"
    assert payload["blocks"][0]["color"] == "#ea580c"
    assert payload["blocks"][0]["external_id"] == "oktools-plan-2026-12-17-sendeblock"


@pytest.mark.django_db
def test__playout_schedule__block_past_midnight_keeps_the_plan_day():
    """A block running past midnight has weekday, date and colour of the plan day."""
    _make_blocks(("Nachtblock", "22:00", "02:00"))
    payload = _payload([_row(900001, "22:00", 3600), _row(900002, "00:30", 600)],
                       plan_date=date(2026, 12, 17))

    block = payload["blocks"][0]
    assert block["name"] == "Nachtblock Do 17.12.2026"
    assert block["color"] == "#ea580c"
    assert [i["start"] for i in block["items"]] == ["22:00:00", "00:30:00"]


@pytest.mark.django_db
def test__playout_schedule__changed_weekday_colour_goes_into_the_payload():
    """A colour changed in the planning settings is sent; upper case is sent lower case."""
    config = PlanungConfig.get_config()
    config.block_color_do = "#ABCDEF"
    config.save()
    _make_blocks(("Tagesblock", "10:00", "14:00"))

    payload = _payload([], plan_date=date(2026, 12, 17))
    assert payload["blocks"][0]["color"] == "#abcdef"
    assert _payload([], plan_date=date(2026, 12, 18))["blocks"][0]["color"] == "#9333ea"


def test__day_name__uses_its_own_weekday_list_not_the_locale():
    """The weekday comes from a fixed German list, whatever the active language."""
    from django.utils import translation
    from planung.services import broadcast_blocks

    with translation.override("en"):
        assert broadcast_blocks.day_name("Prime 18-20", date(2026, 12, 17)) == "Prime 18-20 Do 17.12.2026"


@pytest.mark.django_db
@pytest.mark.parametrize("value, valid", [
    ("#2563eb", True), ("#ABCDEF", True), ("2563eb", False), ("#2563e", False),
    ("#2563ebb", False), ("#gggggg", False), ("", False),
])
def test__planung_config__weekday_colour_is_validated(value, valid):
    """Weekday colours must be #RRGGBB."""
    from django.core.exceptions import ValidationError

    config = PlanungConfig.get_config()
    config.block_color_mo = value
    if valid:
        config.full_clean()
    else:
        with pytest.raises(ValidationError) as error:
            config.full_clean()
        assert "block_color_mo" in error.value.message_dict
