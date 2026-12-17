from datetime import timedelta
from django.utils import timezone
from licenses.models import License
from licenses.models import default_category
from planung.services.validation_service import PlanningValidationError
from planung.services.validation_service import validate_day_plan_payload
import pytest


@pytest.fixture
def license_obj(user):
    """Create a valid license for planning tests."""
    profile = user.profile
    profile.verified = True
    profile.save()
    return License.objects.create(
        profile=profile,
        category=default_category(),
        title="Planning Test License",
        subtitle="",
        description="",
        duration=timedelta(minutes=15),
        further_persons="",
        suggested_date=timezone.now().date(),
        repetitions_allowed=True,
        media_authority_exchange_allowed=True,
        youth_protection_necessary=False,
        store_in_ok_media_library=True,
    )


def test__planung__validation__rejects_overlap():
    """Validation fails when schedule contains overlapping items."""
    payload = {
        "date": "2026-02-07",
        "items": [
            {"number": 100, "start": "18:00:00", "duration": 600},
            {"number": 200, "start": "18:05:00", "duration": 600},
        ],
        "draft": True,
    }

    with pytest.raises(PlanningValidationError) as exc:
        validate_day_plan_payload(payload)

    assert any("overlap" in e["message"].lower() for e in exc.value.errors)


@pytest.mark.django_db
def test__planung__validation__normalizes_valid_payload():
    """Validation returns normalized strongly typed payload.

    Needs the database because validation also checks the youth protection
    window of every licence in the payload.
    """
    payload = {
        "date": "2026-02-07",
        "items": [
            {"number": "123", "start": "18:00", "duration": "300"},
        ],
        "draft": False,
        "planned": True,
        "comment": "ok",
    }

    validated = validate_day_plan_payload(payload)
    assert validated.plan_date.isoformat() == "2026-02-07"
    assert validated.items[0]["number"] == 123
    assert validated.items[0]["duration"] == 300
    assert validated.planned is True



def test__planung__validation__overlap_names_both_items():
    """The overlap message names both items with number and time, not a row index."""
    from django.utils import translation

    payload = {
        "date": "2026-12-20",
        "items": [
            {"number": 19100, "title": "Stadtrat", "start": "10:00:00", "duration": 1200},
            {"number": 19097, "title": "Kochen", "start": "10:15:00", "duration": 1500},
        ],
    }
    with translation.override("de"), pytest.raises(PlanningValidationError) as exc:
        validate_day_plan_payload(payload)

    messages = [e["message"] for e in exc.value.errors]
    assert messages == [
        "Kochen (Nr. 19097), 10:15–10:40, überschneidet sich mit Stadtrat (Nr. 19100), 10:00–10:20."
    ]
    assert "items[" not in messages[0]


def test__planung__validation__long_item_overlapping_a_later_one_is_found():
    """A long item that covers more than its direct neighbour is reported for each."""
    payload = {
        "date": "2026-12-20",
        "items": [
            {"number": 1, "title": "Lang", "start": "10:00:00", "duration": 7200},
            {"number": 2, "title": "Kurz", "start": "10:30:00", "duration": 600},
            {"number": 3, "title": "Spaeter", "start": "11:00:00", "duration": 600},
        ],
    }
    with pytest.raises(PlanningValidationError) as exc:
        validate_day_plan_payload(payload)

    assert [e["conflicts_with"] for e in exc.value.errors] == [0, 0]


def test__planung__validation__other_messages_name_the_item():
    """Errors about one row say which item it is."""
    from django.utils import translation

    payload = {
        "date": "2026-12-20",
        "items": [
            {"number": 19100, "title": "Stadtrat", "start": "25:00", "duration": 600},
            {"number": 19099, "title": "Kultur", "start": "10:00", "duration": 0},
        ],
    }
    with translation.override("de"), pytest.raises(PlanningValidationError) as exc:
        validate_day_plan_payload(payload)

    messages = [e["message"] for e in exc.value.errors]
    assert messages[0].startswith("Stadtrat (Nr. 19100): ")
    assert messages[1].startswith("Kultur (Nr. 19099): ")
