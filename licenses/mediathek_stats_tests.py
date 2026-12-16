"""Media library statistics: logging in, renewing the tokens, collecting per day, showing."""

from datetime import date
from datetime import timedelta
from django.urls import reverse
from django.utils import timezone
from licenses.models import License
from licenses.models import LicensesConfig
from licenses.models import MediathekDay
from licenses.models import MediathekVideo
from licenses.services import mediathek_stats
from unittest import mock
import pytest


UUID = '9a4d2b1e-0f3c-4c55-8f6e-1b2c3d4e5f60'
BASE = 'https://lokalmedial.de'


class Response:
    """Just enough of ``requests.Response``."""

    def __init__(self, payload, status=200):
        self.payload, self.status_code = payload, status

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f'HTTP {self.status_code}')


class FakePeerTube:
    """A media library with one video watched on two days."""

    def __init__(self, views=7):
        self.views = views
        self.calls = []
        self.ranges = []
        self.refresh_ok = True

    def get(self, url, params=None, headers=None, timeout=None):
        path = url.removeprefix(BASE)
        self.calls.append(path)
        if 'timeseries' in path:
            self.ranges.append((params['startDate'], params['endDate']))
        if path == '/api/v1/oauth-clients/local':
            return Response({'client_id': 'cid', 'client_secret': 'csec'})
        if headers and headers.get('Authorization') == 'Bearer expired':
            return Response({}, 401)
        if path == f'/api/v1/videos/{UUID}':
            return Response({'views': self.views, 'duration': 600, 'publishedAt': '2026-11-20T10:00:00Z'})
        if path.endswith('/timeseries/viewers'):
            return Response({'groupInterval': '1 day', 'data': [
                {'date': '2026-11-20T23:00:00.000Z', 'value': 3},    # 21.11. in Berlin
                {'date': '2026-11-21T23:00:00.000Z', 'value': 0},
                {'date': '2026-11-22T23:00:00.000Z', 'value': 4}]})
        if path.endswith('/timeseries/aggregateWatchTime'):
            return Response({'groupInterval': '1 day', 'data': [
                {'date': '2026-11-20T23:00:00.000Z', 'value': 900},
                {'date': '2026-11-22T23:00:00.000Z', 'value': 1200}]})
        if path.endswith('/stats/retention'):
            return Response({'data': [{'second': 0, 'retentionPercent': 100},
                                      {'second': 540, 'retentionPercent': 50}]})
        return Response({}, 404)

    def post(self, url, data=None, timeout=None):
        if data['grant_type'] == 'password':
            if data['password'] != 'secret':
                return Response({'error': 'invalid_grant', 'error_description': 'Invalid credentials'}, 400)
            return Response({'access_token': 'a1', 'refresh_token': 'r1', 'expires_in': 86400,
                             'refresh_token_expires_in': 1209600})
        if not self.refresh_ok:
            return Response({'error': 'invalid_grant', 'error_description': 'Invalid refresh token'}, 400)
        return Response({'access_token': 'a2', 'refresh_token': 'r2', 'expires_in': 86400})


@pytest.fixture
def peertube(settings):
    settings.PEERTUBE_CHANNEL = '@okmq@lokalmedial.de'
    fake = FakePeerTube()
    with mock.patch.object(mediathek_stats, 'requests', fake):
        yield fake


@pytest.fixture
def linked(license):
    License.objects.filter(pk=license.pk).update(mediathek_url=f'{BASE}/videos/watch/{UUID}')
    license.refresh_from_db()
    return license


@pytest.mark.django_db
def test_login_keeps_the_tokens_and_never_the_password(peertube):
    with pytest.raises(mediathek_stats.MediathekLoginError, match='Invalid credentials'):
        mediathek_stats.connect('admin_okmq', 'wrong')
    config = mediathek_stats.connect('admin_okmq', 'secret')
    config.refresh_from_db()
    assert (config.peertube_access_token, config.peertube_refresh_token) == ('a1', 'r1')
    assert 'secret' not in str(LicensesConfig.objects.values().get())


@pytest.mark.django_db
def test_tokens_are_renewed_and_a_lost_login_tells_staff(peertube):
    from notifications.models import NotificationEvent

    config = mediathek_stats.connect('admin_okmq', 'secret')
    assert mediathek_stats.refresh(config).peertube_access_token == 'a1'      # still fresh
    config.peertube_token_expires_at = timezone.now() + timedelta(minutes=10)
    assert mediathek_stats.refresh(config).peertube_refresh_token == 'r2'     # replaced

    peertube.refresh_ok = False
    with pytest.raises(mediathek_stats.MediathekLoginError):
        mediathek_stats.refresh(config, force=True)
    config.refresh_from_db()
    assert not config.peertube_refresh_token and 'Invalid refresh token' in config.peertube_stats_error
    assert NotificationEvent.objects.filter(event_type='licenses.mediathek_login_lost').exists()


@pytest.mark.django_db
def test_views_per_day_are_collected_and_an_unchanged_video_is_not_asked_again(peertube, linked):
    mediathek_stats.connect('admin_okmq', 'secret')
    today = date(2026, 12, 1)
    with mock.patch('django.utils.timezone.localdate', return_value=today):
        result = mediathek_stats.collect()
    assert result == {'films': 1, 'asked': 1, 'failed': 0}
    video = MediathekVideo.objects.get(license=linked)
    days = {d.date: (d.viewers, d.watch_seconds) for d in video.days.all()}
    assert days == {date(2026, 11, 21): (3, 900), date(2026, 11, 23): (4, 1200)}
    assert (video.views_total, video.end_share, video.collected_through) == (7, 0.5, date(2026, 11, 30))

    peertube.calls.clear()
    with mock.patch('django.utils.timezone.localdate', return_value=today):
        assert mediathek_stats.collect()['asked'] == 0
    assert not [c for c in peertube.calls if 'timeseries' in c]

    numbers = mediathek_stats.period(License.objects.all(), date(2026, 11, 1), date(2026, 12, 1))
    assert numbers == {'views': 7, 'watch_seconds': 2100, 'completed': 4}     # 7 x 50 %, rounded


@pytest.mark.django_db
def test_an_expired_access_token_is_renewed_once(peertube, linked):
    config = mediathek_stats.connect('admin_okmq', 'secret')
    config.peertube_access_token = 'expired'
    config.save()
    mediathek_stats.collect()
    config.refresh_from_db()
    assert config.peertube_access_token == 'a2'
    assert MediathekVideo.objects.filter(license=linked).exists()


def _collected(license, viewers=5, seconds=1800, day=None):
    video = MediathekVideo.objects.create(license=license, uuid=UUID, duration=600, views_total=20,
                                          end_share=0.4, collected_through=timezone.localdate())
    MediathekDay.objects.create(video=video, date=day or timezone.localdate() - timedelta(days=2),
                                viewers=viewers, watch_seconds=seconds)
    return video


@pytest.mark.django_db
def test_staff_see_the_period_and_can_download_it(client, admin_user, linked):
    _collected(linked)
    client.force_login(admin_user)
    url = reverse('admin:licenses_mediathekvideo_changelist')
    page = client.get(url, secure=True)
    assert page.status_code == 200
    assert page.context['totals']['views'] == 5
    old = client.get(url + '?von=2020-01-01&bis=2020-12-31', secure=True)
    assert old.context['totals']['views'] == 0
    assert client.get(url, secure=True).context['period'].start == date(2020, 1, 1)   # kept for paging
    csv = client.get(url + f'?von={timezone.localdate().year}-01-01&export=csv', secure=True)
    assert csv['Content-Type'].startswith('text/csv')
    assert f'{linked.number};' in csv.content.decode('utf-8-sig')


@pytest.mark.django_db
def test_login_from_the_settings_page(client, admin_user, peertube):
    client.force_login(admin_user)
    config = LicensesConfig.get_config()
    url = reverse('admin:licenses_licensesconfig_change', args=[config.pk])
    form = client.get(url, secure=True).context['adminform'].form
    data = {name: value for name, value in form.initial.items() if value is not None}
    data.update(peertube_username='admin_okmq', peertube_password='secret',
                notification_media_authority_names=[])
    response = client.post(url, data, secure=True)
    assert response.status_code == 302, response.context['adminform'].form.errors if response.context else ''
    config.refresh_from_db()
    assert config.peertube_refresh_token == 'r1'
    assert config.peertube_username == 'admin_okmq'
    status = client.get(url, secure=True).context['adminform'].form.instance
    assert status.peertube_refresh_token and not status.peertube_stats_error


@pytest.mark.django_db
def test_people_see_their_numbers(client, user, linked):
    _collected(linked)
    client.force_login(user)
    assert client.get(reverse('dashboard')).context['mediathek']['last30']['views'] == 5
    details = client.get(reverse('licenses:details', args=[linked.pk]))
    assert details.context['mediathek']['year']['views'] == 5
    assert b'mediathek-stats' in details.content


@pytest.mark.django_db
def test_the_year_in_review_uses_the_collected_numbers(linked, settings, tmp_path):
    from rueckblick.services.media import library_numbers

    settings.MEDIA_ROOT = str(tmp_path)          # no export of the year
    _collected(linked, day=date(2025, 6, 1))
    fetch = library_numbers(2025)
    assert fetch(linked.mediathek_url) == {'views': 5, 'watch_seconds': 1800, 'completed': 2, 'in_year': True}
    assert fetch(f'{BASE}/w/unknown') == {'views': 0, 'in_year': True}


@pytest.mark.django_db
def test_a_short_range_is_asked_as_days_not_hours(peertube, linked):
    """PeerTube answers ranges under 15 days in hours: a new video is asked for 15 days."""
    from datetime import datetime

    mediathek_stats.connect('admin_okmq', 'secret')
    with mock.patch('django.utils.timezone.localdate', return_value=date(2026, 11, 24)):
        mediathek_stats.collect()       # published 20.11., so only four days to ask
    for start, end in peertube.ranges:
        span = datetime.fromisoformat(end) - datetime.fromisoformat(start)
        assert span >= timedelta(days=15)
    video = MediathekVideo.objects.get(license=linked)
    assert {d.date for d in video.days.all()} == {date(2026, 11, 21), date(2026, 11, 23)}
