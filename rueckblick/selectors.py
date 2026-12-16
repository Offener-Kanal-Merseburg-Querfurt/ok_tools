"""The numbers of a year in review, read from broadcasts, rentals and rooms.

Broadcasts count what went on air in the year (``Contribution.broadcast_date``),
whenever the release (Freistellung) was made, so older programmes that were
repeated count too. A film is new in the year when its very first broadcast
falls into the year: imported old releases carry the import date in
``created_at``, their first broadcast is older. Screen boards (text panels)
are no films and are left out.

The cards tell time on air rather than counts, so the months and the
programme of the year are measured in airtime. Media library numbers come
from PeerTube (``License.mediathek_url``, see ``services/media.py``): of the
year when its export is loaded, otherwise the views so far.

A channel that does not keep its broadcasts in OK-Tools switches off
``RueckblickConfig.count_broadcasts`` (``broadcasts=False`` below): new films
are then the releases (Freistellungen) made in the year that are confirmed or
have a video file, and everybody with a new film, a rental or a room booking
gets cards.

Cards go only to users of the channel itself (profile's media authority =
the organization's own, see ``notifications.org``); without one set, to all.
"""

from collections import Counter
from dataclasses import dataclass
from dataclasses import field
from datetime import timedelta
from django.apps import apps
from django.contrib.auth import get_user_model
from django.db.models import Min
from django.db.models import Q
from django.db.models.functions import Coalesce
from django.utils import timezone
from typing import List
import datetime


RENTED = ('issued', 'returned', 'closed')


@dataclass
class YearStats:
    """Everything the cards of one user and year show."""

    year: int
    airings: int = 0
    airtime: timedelta = timedelta(0)
    shows: int = 0
    premieres: int = 0
    waiting: int = 0
    repeats: int = 0
    older_shows: int = 0
    top_show: str = ''
    top_show_airings: int = 0
    top_show_airtime: int = 0                  # seconds
    premiere_titles: List[str] = field(default_factory=list)
    premiere_runtime: int = 0                  # seconds, length of the new films together
    photo_licenses: List[int] = field(default_factory=list)   # license numbers to take a frame from
    photo_titles: List[str] = field(default_factory=list)     # their titles, shown under the pictures
    months: List[int] = field(default_factory=lambda: [0] * 12)
    month_airtime: List[int] = field(default_factory=lambda: [0] * 12)   # minutes
    premiere_months: List[int] = field(default_factory=lambda: [0] * 12)  # new films by first broadcast
    views: int = 0
    views_in_year: bool = False                # False: views so far, not only of the year
    watch_seconds: int = 0
    completed: int = 0                         # views that went (nearly) to the end
    viewed_films: int = 0
    top_viewed: str = ''
    top_viewed_views: int = 0
    rentals: int = 0
    rental_days: int = 0
    top_item: str = ''
    room_hours: int = 0
    top_room: str = ''
    rental_people: int = 0

    def as_dict(self) -> dict:
        """JSON-friendly numbers (airtime in seconds) for the admin."""
        data = dict(self.__dict__)
        data['airtime'] = int(self.airtime.total_seconds())
        return data


def year_bounds(year: int):
    """Start of the year and of the next one, in the local time zone."""
    tz = timezone.get_current_timezone()
    start = datetime.datetime(year, 1, 1, tzinfo=tz)
    end = datetime.datetime(year + 1, 1, 1, tzinfo=tz)
    return start, end


def _films():
    from licenses.models import License

    return License.objects.filter(is_screen_board=False)


def _airings(year: int):
    from contributions.models import Contribution

    start, end = year_bounds(year)
    # Only what has been on air: the schedule may already hold future dates.
    return Contribution.objects.filter(
        broadcast_date__gte=start, broadcast_date__lt=min(end, timezone.now()),
        license__is_screen_board=False)


def _with_video() -> Q:
    """Releases with a video file: linked to one, or one with their number is available."""
    if not apps.is_installed('media_files'):
        return Q(pk__in=[])
    from media_files.models import VideoFile

    return (Q(video_file__isnull=False)
            | Q(number__in=VideoFile.objects.filter(is_available=True).values('number')))


def _new_films(year: int, skip=frozenset()):
    """The new films when broadcasts are not counted: releases of the year, confirmed or with a video.

    Some channels confirm late; a release with its video delivered is a film
    all the same, an empty request without a video is not.
    """
    start, end = year_bounds(year)
    return (_films().filter(created_at__gte=start, created_at__lt=end)
            .filter(Q(confirmed=True) | _with_video())
            .exclude(pk__in=skip))


def _renters(year: int):
    """Users with a rental or room booking (issued or later) touching the year."""
    from rental.models import RentalRequest

    start, end = year_bounds(year)
    return (RentalRequest.objects.filter(status__in=RENTED)
            .annotate(begin=Coalesce('actual_start_date', 'requested_start_date'),
                      finish=Coalesce('actual_end_date', 'requested_end_date',
                                      'actual_start_date', 'requested_start_date'))
            .filter(begin__lt=end, finish__gte=start)
            .values('user'))


def recipients(year: int, skip=frozenset(), broadcasts=True):
    """Active users who get cards for the year.

    Counting broadcasts: at least one broadcast in the year (of a film not in
    ``skip``). Without: a new film (release of the year, confirmed or with a
    video), a rental or a room booking in the year. Only users of the
    channel's own media authority, when one is set.
    """
    from notifications.org import own_media_authority

    users = get_user_model().objects.filter(is_active=True).select_related('profile').order_by('pk')
    own = own_media_authority()
    if own is not None:                      # people of other channels get no cards here
        users = users.filter(profile__media_authority=own)
    if broadcasts:
        if not apps.is_installed('contributions'):
            return users.none()
        return users.filter(profile__in=_airings(year).exclude(license__in=skip).values('license__profile'))
    found = Q(pk__in=[])
    if apps.is_installed('licenses'):
        found |= Q(profile__in=_new_films(year, skip).values('profile'))
    if apps.is_installed('rental'):
        found |= Q(pk__in=_renters(year))
    return users.filter(found)


def _broadcast_stats(stats: YearStats, user, guests=frozenset(), skip=frozenset()) -> None:
    """Count the broadcasts of one user, or of the whole channel when ``user`` is None.

    Films in ``guests`` (info blocks) count on air but are no new films of the
    channel; films in ``skip`` (guest contributions) are not counted at all.
    """
    start, end = year_bounds(stats.year)
    airings = _airings(stats.year).exclude(license__in=skip)
    if user is not None:
        airings = airings.filter(license__profile__okuser=user)
    airings = list(airings.select_related('license').order_by('broadcast_date'))
    if not airings:
        return
    tz = timezone.get_current_timezone()
    per_show = Counter()
    time_per_show = Counter()
    titles = {}
    numbers = {}
    month_seconds = [0.0] * 12
    for airing in airings:
        license = airing.license
        stats.airtime += license.duration or timedelta(0)
        month = airing.broadcast_date.astimezone(tz).month - 1
        stats.months[month] += 1
        month_seconds[month] += (license.duration or timedelta(0)).total_seconds()
        numbers[license.pk] = license.number
        per_show[license.pk] += 1
        time_per_show[license.pk] += (license.duration or timedelta(0)).total_seconds()
        titles[license.pk] = license.title or str(license)
    stats.airings = len(airings)
    stats.shows = len(per_show)

    first = dict(_films().filter(pk__in=per_show)
                 .annotate(first=Min('contribution__broadcast_date'))
                 .values_list('pk', 'first'))
    premieres = sorted((pk for pk in per_show
                        if first.get(pk) and first[pk] >= start and pk not in guests),
                       key=lambda pk: first[pk])
    stats.premieres = len(premieres)
    for pk in premieres:
        stats.premiere_months[first[pk].astimezone(tz).month - 1] += 1
    stats.premiere_titles = [titles[pk] for pk in premieres]
    durations = {a.license_id: a.license.duration or timedelta(0) for a in airings}
    stats.premiere_runtime = int(sum(durations[pk].total_seconds() for pk in premieres))
    stats.older_shows = stats.shows - stats.premieres
    stats.repeats = stats.airings - stats.premieres
    stats.month_airtime = [round(seconds / 60) for seconds in month_seconds]

    # The programme longest on air; on a tie the one aired more often, then the first aired.
    order = {pk: i for i, pk in enumerate(dict.fromkeys(a.license_id for a in airings))}
    best = max(per_show, key=lambda pk: (time_per_show[pk], per_show[pk], -order[pk]))
    stats.top_show = titles[best]
    stats.top_show_airings = per_show[best]
    stats.top_show_airtime = int(time_per_show[best])

    # Films for the pictures: the new ones longest on air; without new films
    # the programmes longest on air. A few more than shown, in case a frame fails.
    by_time = sorted(per_show, key=lambda pk: (-time_per_show[pk], order[pk]))
    chosen = [pk for pk in by_time if pk in premieres] if premieres else by_time
    stats.photo_licenses = [numbers[pk] for pk in chosen[:4]]
    stats.photo_titles = [titles[pk] for pk in chosen[:4]]


def _release_stats(stats: YearStats, user, skip=frozenset()) -> None:
    """New films by release date, of one user or of the channel when ``user`` is None."""
    films = _new_films(stats.year, skip)
    if user is not None:
        films = films.filter(profile__okuser=user)
    films = list(films.order_by('created_at', 'pk'))
    if not films:
        return
    tz = timezone.get_current_timezone()

    def seconds(film):
        return (film.duration or timedelta(0)).total_seconds()

    stats.premieres = len(films)
    for film in films:
        stats.premiere_months[film.created_at.astimezone(tz).month - 1] += 1
    stats.premiere_titles = [film.title or str(film) for film in films]
    stats.premiere_runtime = int(sum(seconds(film) for film in films))
    # Pictures of the longest new films; a few more than shown, in case a frame fails.
    longest = sorted(films, key=lambda film: -seconds(film))[:4]
    stats.photo_licenses = [film.number for film in longest]
    stats.photo_titles = [film.title or str(film) for film in longest]


def _waiting(stats: YearStats, user, skip=frozenset()) -> None:
    """Films of the year not yet on air: today's queue, so only told for the running year."""
    if stats.year != timezone.localdate().year:
        return
    start, end = year_bounds(stats.year)
    films = _films().filter(confirmed=True, created_at__gte=start, created_at__lt=end,
                            contribution__isnull=True).exclude(pk__in=skip)
    if user is not None:
        films = films.filter(profile__okuser=user)
    stats.waiting = films.count()


def _clip(begin, finish, start, end):
    """Return the part of [begin, finish) inside [start, end), or None."""
    if begin is None:
        return None
    finish = finish or begin
    begin, finish = max(begin, start), min(finish, end)
    return (begin, finish) if finish >= begin else None


def _rental_stats(stats: YearStats, user) -> None:
    """Rentals and room hours of one user, or of everybody when ``user`` is None."""
    if not apps.is_installed('rental'):
        return
    from rental.models import RentalItem
    from rental.models import RentalRequest
    from rental.models import RoomRental

    start, end = year_bounds(stats.year)
    tz = timezone.get_current_timezone()
    requests = RentalRequest.objects.filter(status__in=RENTED).exclude(rental_type='room')
    if user is not None:
        requests = requests.filter(user=user)
    days = set()
    counted = 0
    people = set()
    for request in requests:
        span = _clip(request.actual_start_date or request.requested_start_date,
                     request.actual_end_date or request.requested_end_date, start, end)
        if span is None:
            continue
        counted += 1
        people.add(request.user_id)
        day = span[0].astimezone(tz).date()
        last = span[1].astimezone(tz).date()
        while day <= last:
            days.add(day)
            day += timedelta(days=1)
    stats.rentals = counted
    stats.rental_days = len(days)
    stats.rental_people = len(people)
    if counted:
        items = Counter()
        for item in (RentalItem.objects
                     .filter(rental_request__in=requests)
                     .select_related('inventory_item')):
            request_start = item.rental_request.actual_start_date or item.rental_request.requested_start_date
            if request_start and start <= request_start < end and item.inventory_item_id:
                # By description, so two cameras of the same model count together.
                items[item.inventory_item.description or str(item.inventory_item)] += 1
        if items:
            # The first line only: descriptions often list the accessories below.
            stats.top_item = items.most_common(1)[0][0].strip().splitlines()[0].strip()

    seconds = Counter()
    rooms = RoomRental.objects.filter(rental_request__status__in=RENTED)
    if user is not None:
        rooms = rooms.filter(rental_request__user=user)
    for room in rooms.select_related('room', 'rental_request'):
        span = _clip(room.requested_start_date or room.rental_request.requested_start_date,
                     room.requested_end_date or room.rental_request.requested_end_date, start, end)
        if span is None:
            continue
        seconds[str(room.room)] += (span[1] - span[0]).total_seconds()
    stats.room_hours = round(sum(seconds.values()) / 3600)
    if stats.room_hours:
        stats.top_room = seconds.most_common(1)[0][0]


def _mediathek_stats(stats: YearStats, user, fetch_views, broadcasts=True) -> None:
    """Add the library numbers of the user's films of the year that have a link.

    The films of the year are those on air in it, or without counting
    broadcasts the new films. ``fetch_views(url)`` returns a dict (``views``,
    optionally ``watch_seconds``, ``completed`` and ``in_year``) or None when
    the video cannot be read.
    """
    start, end = year_bounds(stats.year)
    if broadcasts:
        films = _films().filter(contribution__broadcast_date__gte=start,
                                contribution__broadcast_date__lt=min(end, timezone.now()))
    else:
        films = _new_films(stats.year)
    films = (films.filter(profile__okuser=user)
             .exclude(mediathek_url__isnull=True).exclude(mediathek_url='')
             .distinct())
    best = (0, '')
    for film in films:
        numbers = fetch_views(film.mediathek_url)
        if numbers is None:
            continue
        views = numbers.get('views') or 0
        stats.views += views
        stats.watch_seconds += numbers.get('watch_seconds') or 0
        stats.completed += numbers.get('completed') or 0
        stats.views_in_year = stats.views_in_year or bool(numbers.get('in_year'))
        stats.viewed_films += 1
        best = max(best, (views, film.title or str(film)))
    stats.top_viewed_views, stats.top_viewed = best
    if not stats.views:
        stats.viewed_films = 0


def year_stats(user, year: int, fetch_views=None, broadcasts=True) -> YearStats:
    """Count the numbers of one user's year; ``fetch_views(url)`` reads media library numbers.

    ``broadcasts=False``: new films by release date, nothing about time on air.
    """
    stats = YearStats(year=year)
    if broadcasts and apps.is_installed('contributions'):
        _broadcast_stats(stats, user)
        _waiting(stats, user)
        if fetch_views and stats.airings:
            _mediathek_stats(stats, user, fetch_views)
    elif not broadcasts and apps.is_installed('licenses'):
        _release_stats(stats, user)
        if fetch_views and stats.premieres:
            _mediathek_stats(stats, user, fetch_views, broadcasts=False)
    _rental_stats(stats, user)
    return stats


def has_cards(stats: YearStats, broadcasts=True) -> bool:
    """Whether the year has something for personal cards: a broadcast, or without counting them any activity."""
    if broadcasts:
        return bool(stats.airings)
    return bool(stats.premieres or stats.rentals or stats.room_hours)


# --- the channel's own year ----------------------------------------------------------

REEL_MARK = '_Reel_'     # reels are stored as <number>_Reel_<yymmdd>.mp4 next to the programme


@dataclass
class ChannelStats(YearStats):
    """The numbers of the whole channel: the broadcasts of everybody plus the other modules."""

    producers: int = 0             # people with a broadcast in the year
    new_profiles: int = 0          # verified profiles registered in the year
    new_members: int = 0           # of them, members from the start
    guest_films: int = 0           # films taken over from other channels in the year
    exported: int = 0              # own films given to the exchange for the first time
    licenses: int = 0              # releases of the year that are confirmed
    signed_digital: int = 0        # of them, signed on a tablet or phone
    live: int = 0                  # live broadcasts
    projects: int = 0
    participants: int = 0
    project_hours: int = 0
    top_age: str = ''              # the age group with most participants, e.g. '11-14'
    top_age_count: int = 0
    projects_outside: int = 0      # projects at an outside place
    reels: int = 0
    reel_films: int = 0
    new_items: int = 0             # devices added to the inventory
    library_videos: int = 0


IMPORT_DAY = 100              # more devices added on one day: an import

AGE_GROUPS = (
    ('tn_0_bis_6', '0–6'), ('tn_7_bis_10', '7–10'), ('tn_11_bis_14', '11–14'),
    ('tn_15_bis_18', '15–18'), ('tn_19_bis_34', '19–34'), ('tn_35_bis_50', '35–50'),
    ('tn_51_bis_65', '51–65'), ('tn_ueber_65', '65+'),
)


GUEST_CATEGORY = 'Gastbeitrag'


def guest_films() -> set:
    """Films that are no production of the channel.

    Their author's profile belongs to another channel ("Organisation", when the
    own one is set in the organization settings), their category is
    "Gastbeitrag", or they were taken over from the exchange.
    """
    from django.utils.translation import gettext
    from notifications.org import own_media_authority

    films = set(_films().filter(category__name__in={GUEST_CATEGORY, gettext(GUEST_CATEGORY)})
                .values_list('pk', flat=True))
    authority = own_media_authority()
    if authority is not None:
        films |= set(_films().exclude(profile__media_authority=authority).values_list('pk', flat=True))
    if apps.is_installed('austausch'):
        from austausch.models import ExchangeImport

        films |= set(ExchangeImport.objects.filter(status='completed', license__isnull=False)
                     .values_list('license_id', flat=True))
    return films


def _not_new(year: int) -> set:
    """Films of the channel on air that are no new films: info blocks."""
    return set(_films().filter(infoblock=True).values_list('pk', flat=True))


def _people_stats(stats: ChannelStats, start, end) -> None:
    from registration.models import Profile

    new = Profile.objects.filter(created_at__gte=start, created_at__lt=end, verified=True)
    stats.new_profiles = new.count()
    stats.new_members = new.filter(member=True).count()


def _license_stats(stats: ChannelStats, start, end, skip=frozenset()) -> None:
    films = _films().filter(created_at__gte=start, created_at__lt=end, confirmed=True).exclude(pk__in=skip)
    if apps.is_installed('austausch'):
        from austausch.models import ExchangeImport

        films = films.exclude(pk__in=ExchangeImport.objects.filter(license__isnull=False)
                              .values('license_id'))
    stats.licenses = films.count()
    stats.signed_digital = films.exclude(signature_signed_at__isnull=True).count()
    stats.live = _airings(stats.year).filter(license__is_live=True).exclude(license__in=skip).count()


def _exchange_stats(stats: ChannelStats, start, end) -> None:
    if not apps.is_installed('austausch'):
        return
    from austausch.models import ExchangeImport
    from austausch.models import ExportedLicense

    stats.guest_films = (ExchangeImport.objects
                         .filter(status='completed', completed_at__gte=start, completed_at__lt=end)
                         .values('license_id').distinct().count())
    stats.exported = ExportedLicense.objects.filter(first_exported_at__gte=start,
                                                    first_exported_at__lt=end).count()


def _project_stats(stats: ChannelStats, start, end) -> None:
    if not apps.is_installed('projects'):
        return
    from django.db.models import Sum
    from projects.models import Project

    projects = Project.objects.filter(date__gte=start.date(), date__lt=end.date())
    stats.projects = projects.count()
    if not stats.projects:
        return
    names = [name for name, _label in AGE_GROUPS] + ['tn_age_not_given']
    sums = projects.aggregate(**{name: Sum(name) for name in names}, time=Sum('duration'))
    stats.participants = sum(sums[name] or 0 for name in names)
    stats.project_hours = round((sums['time'] or timedelta(0)).total_seconds() / 3600)
    best = max(AGE_GROUPS, key=lambda group: sums[group[0]] or 0)
    stats.top_age, stats.top_age_count = best[1], sums[best[0]] or 0
    stats.projects_outside = projects.filter(external_venue=True).count()


def _reel_stats(stats: ChannelStats, start, end) -> None:
    if not apps.is_installed('media_files'):
        return
    from media_files.models import VideoFile

    reels = VideoFile.objects.filter(filename__contains=REEL_MARK,
                                     last_modified__gte=start, last_modified__lt=end)
    stats.reels = reels.count()
    stats.reel_films = reels.values('number').distinct().count()


def _inventory_stats(stats: ChannelStats, start, end) -> None:
    if not apps.is_installed('inventory'):
        return
    from inventory.models import InventoryItem

    from django.db.models import Count

    # A day with very many devices is the first import of the inventory, no purchases.
    days = (InventoryItem.objects.filter(date_added__gte=start.date(), date_added__lt=end.date())
            .values('date_added').annotate(n=Count('id')).values_list('n', flat=True))
    stats.new_items = sum(n for n in days if n <= IMPORT_DAY)


def _library_stats(stats: ChannelStats, totals) -> None:
    if not totals:
        return
    stats.views = totals.get('views', 0)
    stats.watch_seconds = totals.get('watch_seconds', 0)
    stats.completed = totals.get('completed', 0)
    stats.library_videos = totals.get('videos', 0)
    stats.top_viewed = totals.get('top_title', '')
    stats.top_viewed_views = totals.get('top_views', 0)
    stats.views_in_year = True


def channel_stats(year: int, library=None, broadcasts=True) -> ChannelStats:
    """Count the channel's year; ``library`` are the media library totals of the year.

    ``broadcasts=False``: the new films are the releases of the year (with
    pictures), so the separate releases card and the people on air are left out.
    """
    stats = ChannelStats(year=year)
    start, end = year_bounds(year)
    guests = guest_films()     # only the channel's own production counts
    if broadcasts and apps.is_installed('contributions'):
        _broadcast_stats(stats, None, guests=_not_new(year), skip=guests)
        _waiting(stats, None, skip=guests)
        stats.producers = recipients(year, skip=guests).count()
        _license_stats(stats, start, end, skip=guests)
    elif not broadcasts and apps.is_installed('licenses'):
        _release_stats(stats, None, skip=guests)
    _people_stats(stats, start, end)
    _exchange_stats(stats, start, end)
    _project_stats(stats, start, end)
    _reel_stats(stats, start, end)
    _inventory_stats(stats, start, end)
    _rental_stats(stats, None)
    _library_stats(stats, library)
    return stats
