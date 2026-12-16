"""Media library statistics from PeerTube, collected every night.

PeerTube shows viewers and time watched of a video only to the channel's
owner. OK-Tools logs in once with that user's name and password (the
password is not stored), keeps the OAuth tokens in ``LicensesConfig`` and
refreshes them on every run: an access token lives a day, a refresh token
two weeks and is replaced with every refresh. OK-Tools uses tokens of its
own; tokens of other tools (the Nextcloud importer) stay untouched.

Every night, for each release with a media library link, the views per day
since the last run (on the first run since publication) are read from
``/stats/timeseries`` and kept in ``MediathekDay``; the share of viewers
still watching at 90 % of the length comes from ``/stats/retention``, which
only knows all time. A video whose view counter did not change is not asked
again. If the login stops working, staff get an in-app notification.
"""

from datetime import date
from datetime import datetime
from datetime import time
from datetime import timedelta
from django.conf import settings
from django.db.models import F
from django.db.models import FloatField
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from typing import Optional
import logging
import requests


logger = logging.getLogger('django')

TIMEOUT = 20
CHUNK_DAYS = 28          # PeerTube groups by day only for ranges of about 15 to 60 days
MIN_DAILY_DAYS = 15      # shorter ranges come in 1, 6 or 12 hours: ask at least this many days
END_AT = 0.9             # "to the end": still watching at 90 % of the length
RECHECK_DAYS = 2         # days asked again: viewers are counted when they leave


class MediathekLoginError(Exception):
    """The media library refused the login or the tokens."""


def org_channel() -> str:
    """Return the installation's channel, e.g. ``@okmq@lokalmedial.de``."""
    try:
        from registration.models import OrganizationConfig

        channel = (OrganizationConfig.get_config().peertube_channel or '').strip()
    except Exception:
        channel = ''
    return channel or (getattr(settings, 'PEERTUBE_CHANNEL', '') or '').strip()


def base_url() -> str:
    """Return the address of the media library of the channel."""
    from .peertube_service import resolve_peertube_endpoint

    channel = org_channel()
    return resolve_peertube_endpoint(target_channel=channel, organization_channel=channel).base_url


def _config():
    from licenses.models import LicensesConfig

    return LicensesConfig.get_config()


def _client(base: str) -> dict:
    response = requests.get(f'{base}/api/v1/oauth-clients/local', timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def _token_request(base: str, data: dict) -> dict:
    client = _client(base)
    response = requests.post(f'{base}/api/v1/users/token', timeout=TIMEOUT, data=dict(
        data, client_id=client['client_id'], client_secret=client['client_secret']))
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    if response.status_code >= 400 or not payload.get('access_token'):
        reason = payload.get('error_description') or payload.get('detail') or payload.get('error')
        raise MediathekLoginError(reason or f'HTTP {response.status_code}')
    return payload


def _keep(config, payload: dict) -> None:
    now = timezone.now()
    config.peertube_access_token = payload['access_token']
    config.peertube_refresh_token = payload.get('refresh_token', '')
    config.peertube_token_expires_at = now + timedelta(seconds=int(payload.get('expires_in') or 0))
    refresh = payload.get('refresh_token_expires_in')
    config.peertube_refresh_expires_at = now + timedelta(seconds=int(refresh)) if refresh else None
    config.peertube_stats_error = ''
    config.save()


def connect(username: str, password: str, config=None):
    """Log in once with the owner's name and password and keep only the tokens."""
    config = config or _config()
    payload = _token_request(base_url(), {
        'grant_type': 'password', 'username': username, 'password': password})
    config.peertube_username = username
    _keep(config, payload)
    return config


def disconnect(config=None) -> None:
    """Forget the tokens; the statistics collected so far stay."""
    config = config or _config()
    config.peertube_access_token = config.peertube_refresh_token = ''
    config.peertube_token_expires_at = config.peertube_refresh_expires_at = None
    config.peertube_stats_error = ''
    config.save()


def connected(config=None) -> bool:
    """Whether OK-Tools holds a media library login."""
    config = config or _config()
    return bool(config.peertube_refresh_token)


def _fail(config, message: str) -> None:
    """Drop the tokens and tell staff that the login has to be renewed."""
    from django.apps import apps

    config.peertube_access_token = config.peertube_refresh_token = ''
    config.peertube_stats_error = message
    config.save()
    logger.warning('Media library statistics: login lost (%s)', message)
    if apps.is_installed('notifications'):
        from notifications.services import emit

        emit('licenses.mediathek_login_lost', obj=config,
             payload={'user': config.peertube_username, 'error': message},
             dedup_key=f'licenses.mediathek_login_lost|{timezone.localdate():%Y-%m-%d}')


def refresh(config=None, force: bool = False):
    """Renew the access token when it runs out within the hour (or ``force``)."""
    config = config or _config()
    if not config.peertube_refresh_token:
        raise MediathekLoginError('not connected')
    expires = config.peertube_token_expires_at
    if not force and config.peertube_access_token and expires and expires > timezone.now() + timedelta(hours=1):
        return config
    try:
        payload = _token_request(base_url(), {
            'grant_type': 'refresh_token', 'refresh_token': config.peertube_refresh_token})
    except MediathekLoginError as exc:
        _fail(config, str(exc))
        raise
    _keep(config, payload)
    return config


def _get(config, base: str, path: str, params: Optional[dict] = None):
    for attempt in (1, 2):
        response = requests.get(f'{base}{path}', params=params, timeout=TIMEOUT,
                                headers={'Authorization': f'Bearer {config.peertube_access_token}'})
        if response.status_code == 401 and attempt == 1:
            refresh(config, force=True)
            continue
        response.raise_for_status()
        return response.json()


def _local_midnight(day: date) -> str:
    return timezone.make_aware(datetime.combine(day, time.min)).isoformat()


def _days(config, base: str, uuid: str, start: date, end: date) -> dict:
    """Return ``{date: (viewers, seconds)}`` for the days ``start`` <= day < ``end``."""
    numbers = {}
    while start < end:
        stop = min(end, start + timedelta(days=CHUNK_DAYS))
        # A short range (a new video, the nightly top-up) is asked as 15 days, so the
        # points are whole days; only the days from ``start`` are kept.
        ask_from = min(start, stop - timedelta(days=MIN_DAILY_DAYS))
        params = {'startDate': _local_midnight(ask_from), 'endDate': _local_midnight(stop)}
        series = {}
        for metric in ('viewers', 'aggregateWatchTime'):
            data = _get(config, base, f'/api/v1/videos/{uuid}/stats/timeseries/{metric}', params)
            if data.get('groupInterval') not in (None, '1 day'):
                raise ValueError(f'unexpected interval {data.get("groupInterval")}')
            for point in data.get('data', []):
                moment = parse_datetime(point['date'])
                day = timezone.localtime(moment).date() if moment else None
                if day and start <= day < stop:
                    series.setdefault(day, [0, 0])[metric != 'viewers'] += int(point.get('value') or 0)
        numbers.update({day: tuple(values) for day, values in series.items()})
        start = stop
    return numbers


def _end_share(config, base: str, uuid: str, duration: int) -> Optional[float]:
    data = _get(config, base, f'/api/v1/videos/{uuid}/stats/retention').get('data') or []
    if not data or not duration:
        return None
    target = duration * END_AT
    point = min(data, key=lambda p: abs(p.get('second', 0) - target))
    return max(0.0, min(1.0, float(point.get('retentionPercent') or 0) / 100))


def collect_video(config, base: str, license, today: Optional[date] = None) -> bool:
    """Bring one release's numbers up to yesterday; return whether anything was asked."""
    from licenses.models import MediathekDay
    from licenses.models import MediathekVideo

    from .peertube_service import video_uuid

    uuid = video_uuid(license.mediathek_url)
    if uuid is None:
        return False
    today = today or timezone.localdate()
    video = MediathekVideo.objects.filter(license=license).first()
    info = _get(config, base, f'/api/v1/videos/{uuid}')
    views = int(info.get('views') or 0)
    duration = int(info.get('duration') or 0)
    if video and str(video.uuid) != uuid:
        video.days.all().delete()       # the link points to another video now
        video.collected_through = None
    if video and video.views_total == views and video.collected_through == today - timedelta(days=1):
        return False
    if video is None:
        video = MediathekVideo(license=license)
    video.uuid, video.duration = uuid, duration
    if video.collected_through:
        start = video.collected_through - timedelta(days=RECHECK_DAYS - 1)
    else:
        published = parse_datetime(info.get('publishedAt') or info.get('createdAt') or '')
        start = timezone.localtime(published).date() if published else today - timedelta(days=365)
    if views and (video.views_total != views or video.collected_through is None):
        days = _days(config, base, uuid, start, today)
        video.save()
        MediathekDay.objects.filter(video=video, date__gte=start, date__lt=today).exclude(date__in=days).delete()
        for day, (viewers, seconds) in days.items():
            if viewers or seconds:
                MediathekDay.objects.update_or_create(
                    video=video, date=day, defaults={'viewers': viewers, 'watch_seconds': seconds})
            else:
                MediathekDay.objects.filter(video=video, date=day).delete()
        video.end_share = _end_share(config, base, uuid, duration)
    video.views_total = views
    video.collected_through = today - timedelta(days=1)
    video.save()
    return True


def collect(limit: Optional[int] = None) -> dict:
    """Collect the numbers of all releases with a media library link."""
    from licenses.models import License

    config = _config()
    if not connected(config):
        return {'skipped': 'not connected'}
    refresh(config)
    base = base_url()
    films = (License.objects.exclude(mediathek_url__isnull=True).exclude(mediathek_url='')
             .filter(mediathek_url__startswith=base).order_by('pk'))
    asked = failed = 0
    for license in films[:limit] if limit else films:
        try:
            asked += collect_video(config, base, license)
        except MediathekLoginError:
            raise
        except Exception as exc:
            failed += 1
            logger.info('Media library statistics: release %s not read (%s)', license.number, exc)
    config.peertube_stats_collected_at = timezone.now()
    config.save(update_fields=['peertube_stats_collected_at'])
    return {'films': films.count(), 'asked': asked, 'failed': failed}


def period(licenses, start: date, end: date) -> dict:
    """Viewers, seconds watched and views to the end of releases for start <= day < end.

    Views to the end are an estimate: viewers of the period times the share
    that watched to the end over all time.
    """
    from licenses.models import MediathekDay

    rows = (MediathekDay.objects
            .filter(video__license__in=licenses, date__gte=start, date__lt=end)
            .aggregate(total_viewers=Coalesce(Sum('viewers'), 0),
                       total_seconds=Coalesce(Sum('watch_seconds'), 0),
                       total_ended=Coalesce(Sum(F('viewers') * F('video__end_share'), output_field=FloatField()), 0.0)))
    return {'views': rows['total_viewers'], 'watch_seconds': rows['total_seconds'],
            'completed': round(rows['total_ended'])}


def overview(licenses) -> Optional[dict]:
    """Numbers for a person's page: last 30 days, this year, views so far; None without data."""
    from licenses.models import MediathekVideo

    videos = MediathekVideo.objects.filter(license__in=licenses)
    if not videos.exists():
        return None
    today = timezone.localdate()
    last30 = period(licenses, today - timedelta(days=30), today)
    year = period(licenses, date(today.year, 1, 1), today + timedelta(days=1))
    for numbers in (last30, year):
        numbers['hours'] = round(numbers['watch_seconds'] / 3600, 1)
    return {
        'last30': last30,
        'year': year,
        'year_number': today.year,
        'views_total': videos.aggregate(total=Coalesce(Sum('views_total'), 0))['total'],
        'films': videos.count(),
        'through': videos.order_by('-collected_through').values_list('collected_through', flat=True).first(),
    }
