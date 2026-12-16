"""The cards of a year in review: what each one says, built from the numbers.

A card holds text only; ``services/render.py`` lays it out as a picture. A card
whose number is zero is not built, so everybody gets only cards with something
on them. New films and time on air come first; the number of broadcasts is
only a side note, repeats get no card of their own.
"""

from dataclasses import dataclass
from dataclasses import field
from datetime import timedelta
from django.utils.dates import MONTHS
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.utils.translation import pgettext
from typing import List
from typing import Optional


MAX_TITLES = 3

@dataclass
class Card:
    """One card: a kicker, then a big value or a title, then a few lines."""

    key: str
    kicker: str
    value: str = ''
    label: str = ''
    title: str = ''
    lines: List[str] = field(default_factory=list)
    bars: Optional[List[int]] = None
    highlight: Optional[int] = None
    pictures: bool = False           # shows the film pictures of the review


def format_airtime(value) -> str:
    """'18 Std. 40 Min.', '45 Min.' or '3 Std.'; seconds are dropped."""
    if not isinstance(value, timedelta):
        value = timedelta(seconds=value or 0)
    minutes = int(value.total_seconds() // 60)
    hours, minutes = divmod(minutes, 60)
    if hours and minutes:
        return _('%(h)s h %(m)s min') % {'h': hours, 'm': minutes}
    if hours:
        return _('%(h)s h') % {'h': hours}
    return _('%(m)s min') % {'m': minutes}


def _quoted(title: str) -> str:
    return _('“%(title)s”') % {'title': title}


def build_cards(stats, name: str, photos: int = 0) -> List[Card]:
    """All cards with something to show, in the order they are told.

    ``photos`` is the number of film pictures (at most two) taken from
    ``stats.photo_licenses``: the new films if there are any, they go on the
    new-films card; otherwise the programmes longest on air, on the airtime card.
    """
    year = stats.year
    cards = [Card(
        key='cover',
        kicker=pgettext('year in review', 'Year in review'),
        title=_('%(name)s, your year %(year)s') % {'name': name, 'year': year},
        lines=[_('This is what you made happen with us this year.')],
    )]

    if stats.premieres or stats.waiting:
        shown = photos if stats.premieres else 0
        lines = []
        if not shown:              # with pictures they carry the titles; the big number is the total
            lines = [_quoted(title) for title in stats.premiere_titles[:MAX_TITLES]]
            more = len(stats.premiere_titles) - MAX_TITLES
            if more > 0:
                lines.append(ngettext('and %(n)s more', 'and %(n)s more', more) % {'n': more})
        if stats.premiere_runtime:
            lines.append(_('%(time)s of new programme') % {'time': format_airtime(stats.premiere_runtime)})
        if stats.waiting:
            lines.append(ngettext(
                '+%(n)s is still waiting for its premiere',
                '+%(n)s are still waiting for their premiere',
                stats.waiting) % {'n': stats.waiting})
        cards.append(Card(
            key='premieres',
            kicker=pgettext('year in review', 'New on air'),
            value=str(stats.premieres),
            label=ngettext('new film', 'new films', stats.premieres),
            lines=lines,
            pictures=bool(shown),
        ))

    if stats.airings:
        cards.append(Card(
            key='airtime',
            kicker=pgettext('year in review', 'On air'),
            value=format_airtime(stats.airtime),
            label=_('of your programmes on air'),
            lines=[ngettext('%(n)s programme', '%(n)s different programmes', stats.shows) % {'n': stats.shows}
                   + ' · ' + ngettext('%(n)s broadcast', '%(n)s broadcasts', stats.airings) % {'n': stats.airings}],
            pictures=bool(photos) and not stats.premieres,
        ))

    if stats.views:
        lines = []
        if stats.watch_seconds:
            lines.append(_('%(time)s watched') % {'time': format_airtime(stats.watch_seconds)})
        if stats.completed:
            lines.append(ngettext('%(n)s time watched to the end', '%(n)s times watched to the end',
                                  stats.completed) % {'n': stats.completed})
        if not lines:
            lines.append(ngettext('of %(n)s film in the media library', 'of %(n)s films in the media library',
                                  stats.viewed_films) % {'n': stats.viewed_films})
        if stats.top_viewed and stats.viewed_films > 1:
            lines.append(_('Most watched: %(title)s') % {'title': _quoted(stats.top_viewed)})
        if stats.views_in_year:
            label = ngettext('view in %(year)s', 'views in %(year)s', stats.views) % {'year': year}
        else:
            label = ngettext('view', 'views', stats.views)
        cards.append(Card(
            key='mediathek',
            kicker=pgettext('year in review', 'Media library'),
            value=str(stats.views),
            label=label,
            lines=lines,
        ))

    if stats.top_show and stats.shows > 1 and stats.top_show_airtime:
        cards.append(Card(
            key='hit',
            kicker=pgettext('year in review', 'Longest on air'),
            title=stats.top_show,
            lines=[_('%(time)s on air') % {'time': format_airtime(stats.top_show_airtime)}],
        ))

    months = list(stats.month_airtime) if any(stats.month_airtime) else None
    if stats.airings and months:
        best = max(range(12), key=lambda i: (months[i], -i))
        cards.append(Card(
            key='month',
            kicker=pgettext('year in review', 'Your strongest month'),
            value=str(MONTHS[best + 1]),
            label=_('%(time)s on air') % {'time': format_airtime(timedelta(minutes=months[best]))},
            bars=months,
            highlight=best,
        ))
    elif not stats.airings and any(stats.premiere_months):
        # Broadcasts not counted: the month with the most new films.
        months = list(stats.premiere_months)
        best = max(range(12), key=lambda i: (months[i], -i))
        cards.append(Card(
            key='month',
            kicker=pgettext('year in review', 'Your strongest month'),
            value=str(MONTHS[best + 1]),
            label=ngettext('%(n)s new film', '%(n)s new films', months[best]) % {'n': months[best]},
            bars=months,
            highlight=best,
        ))

    if stats.rentals:
        lines = [ngettext('%(n)s day out with our equipment', '%(n)s days out with our equipment',
                          stats.rental_days) % {'n': stats.rental_days}]
        if stats.top_item:
            lines.append(_('Most often with you: %(item)s') % {'item': stats.top_item})
        cards.append(Card(
            key='equipment',
            kicker=pgettext('year in review', 'Equipment'),
            value=str(stats.rentals),
            label=ngettext('rental', 'rentals', stats.rentals),
            lines=lines,
        ))

    if stats.room_hours:
        cards.append(Card(
            key='rooms',
            kicker=pgettext('year in review', 'Rooms'),
            value=str(stats.room_hours),
            label=ngettext('hour in our rooms', 'hours in our rooms', stats.room_hours),
            lines=[_('Most often: %(room)s') % {'room': stats.top_room}] if stats.top_room else [],
        ))

    summary = []
    if stats.premieres:
        summary.append(ngettext('%(n)s new film', '%(n)s new films', stats.premieres) % {'n': stats.premieres})
    if stats.airings:
        summary.append(_('%(time)s on air') % {'time': format_airtime(stats.airtime)})
    if stats.views:
        summary.append(ngettext('%(n)s view in the media library', '%(n)s views in the media library',
                                stats.views) % {'n': stats.views})
    if stats.rentals:
        summary.append(ngettext('%(n)s rental', '%(n)s rentals', stats.rentals) % {'n': stats.rentals})
    cards.append(Card(
        key='thanks',
        kicker=pgettext('year in review', 'Thank you'),
        title=_('Thank you, %(name)s!') % {'name': name},
        lines=summary + [_('See you in %(year)s.') % {'year': year + 1}],
    ))
    return cards


def _n(value) -> str:
    """'17.391' in German, '17,391' in English."""
    from django.utils.formats import number_format

    return number_format(value, decimal_pos=0, use_l10n=True, force_grouping=True)


def _hours(seconds) -> str:
    """'3.563 Std.': a year of a channel is counted in hours."""
    hours = round((seconds or 0) / 3600)
    if hours < 10:
        return format_airtime(seconds)
    return _('%(h)s h') % {'h': _n(hours)}


def build_channel_cards(stats, photos: int = 0) -> List[Card]:
    """The cards of the channel's own year; ``photos`` pictures go on the new-films card."""
    year = stats.year
    cards = [Card(
        key='cover',
        kicker=pgettext('year in review', 'Year in review'),
        title=_('Our year %(year)s') % {'year': year},
        lines=[ngettext('This is what %(n)s person brought on air with us.',
                        'This is what %(n)s people brought on air with us.',
                        stats.producers) % {'n': _n(stats.producers)}] if stats.producers else [],
    )]

    if stats.producers or stats.new_profiles:
        lines = []
        if stats.new_profiles:
            lines.append(ngettext('+%(n)s new user', '+%(n)s new users', stats.new_profiles)
                         % {'n': _n(stats.new_profiles)})
        if stats.new_members:
            lines.append(ngettext('of them %(n)s new member', 'of them %(n)s new members', stats.new_members)
                         % {'n': _n(stats.new_members)})
        if stats.producers:
            value, label = stats.producers, ngettext('person on air', 'people on air', stats.producers)
        else:
            value, label = stats.new_profiles, ngettext('new user', 'new users', stats.new_profiles)
            lines = lines[1:]
        cards.append(Card(key='people', kicker=pgettext('year in review', 'People'),
                          value=_n(value), label=label, lines=lines))

    if stats.premieres:
        lines = []
        if not photos:
            lines = [_quoted(title) for title in stats.premiere_titles[:MAX_TITLES]]
        if stats.premiere_runtime:
            lines.append(_('%(time)s of new programme') % {'time': _hours(stats.premiere_runtime)})
        if stats.waiting:
            lines.append(ngettext(
                '+%(n)s is still waiting for its premiere',
                '+%(n)s are still waiting for their premiere',
                stats.waiting) % {'n': _n(stats.waiting)})
        cards.append(Card(
            key='premieres',
            kicker=pgettext('year in review', 'New on air'),
            value=_n(stats.premieres),
            label=ngettext('new film', 'new films', stats.premieres),
            lines=lines,
            pictures=bool(photos),
        ))

    if stats.airings:
        lines = [ngettext('%(n)s programme', '%(n)s different programmes', stats.shows) % {'n': _n(stats.shows)}
                 + ' · ' + ngettext('%(n)s broadcast', '%(n)s broadcasts', stats.airings) % {'n': _n(stats.airings)}]
        if stats.live:
            lines.append(ngettext('%(n)s live broadcast', '%(n)s live broadcasts', stats.live)
                         % {'n': _n(stats.live)})
        cards.append(Card(
            key='airtime',
            kicker=pgettext('year in review', 'On air'),
            value=_hours(stats.airtime.total_seconds()),
            label=_('of programme'),
            lines=lines,
        ))

    if stats.licenses:
        cards.append(Card(
            key='licenses',
            kicker=pgettext('year in review', 'Releases'),
            value=_n(stats.licenses),
            label=ngettext('confirmed release', 'confirmed releases', stats.licenses),
            lines=[ngettext('%(n)s of them signed digitally', '%(n)s of them signed digitally',
                            stats.signed_digital) % {'n': _n(stats.signed_digital)}]
            if stats.signed_digital else [],
        ))

    if stats.views:
        lines = []
        if stats.watch_seconds:
            lines.append(_('%(time)s watched') % {'time': _hours(stats.watch_seconds)})
        if stats.completed:
            lines.append(ngettext('%(n)s time watched to the end', '%(n)s times watched to the end',
                                  stats.completed) % {'n': _n(stats.completed)})
        if stats.top_viewed:
            lines.append(_('Most watched: %(title)s') % {'title': _quoted(stats.top_viewed)})
        cards.append(Card(
            key='mediathek',
            kicker=pgettext('year in review', 'Media library'),
            value=_n(stats.views),
            label=ngettext('view in %(year)s', 'views in %(year)s', stats.views) % {'year': year},
            lines=lines,
        ))

    if stats.projects:
        lines = []
        if stats.participants:
            lines.append(ngettext('%(n)s participant', '%(n)s participants', stats.participants)
                         % {'n': _n(stats.participants)})
        if stats.top_age_count:
            lines.append(_('most of them %(age)s years old (%(n)s)')
                         % {'age': stats.top_age, 'n': _n(stats.top_age_count)})
        if stats.projects_outside:
            lines.append(ngettext('%(n)s of them on site elsewhere', '%(n)s of them on site elsewhere',
                                  stats.projects_outside) % {'n': _n(stats.projects_outside)})
        cards.append(Card(
            key='projects',
            kicker=pgettext('year in review', 'Media education'),
            value=_n(stats.projects),
            label=ngettext('project', 'projects', stats.projects),
            lines=lines,
        ))

    if stats.reels:
        cards.append(Card(
            key='reels',
            kicker=pgettext('year in review', 'Reels'),
            value=_n(stats.reels),
            label=ngettext('reel', 'reels', stats.reels),
            lines=[ngettext('from %(n)s film', 'from %(n)s films', stats.reel_films)
                   % {'n': _n(stats.reel_films)}] if stats.reel_films else [],
        ))

    # What the channel gives to the others comes first, what it takes over is the side line.
    if stats.exported or stats.guest_films:
        if stats.exported:
            value = stats.exported
            label = ngettext('own film passed on to other channels', 'own films passed on to other channels',
                             stats.exported)
            lines = [ngettext('%(n)s film of other channels taken over', '%(n)s films of other channels taken over',
                              stats.guest_films) % {'n': _n(stats.guest_films)}] if stats.guest_films else []
        else:
            value = stats.guest_films
            label = ngettext('film from other channels', 'films from other channels', stats.guest_films)
            lines = []
        cards.append(Card(
            key='exchange',
            kicker=pgettext('year in review', 'Exchange'),
            value=_n(value),
            label=label,
            lines=lines,
        ))

    if stats.rentals:
        lines = [ngettext('by %(n)s person', 'by %(n)s people', stats.rental_people)
                 % {'n': _n(stats.rental_people)}]
        if stats.top_item:
            lines.append(_('Most often out: %(item)s') % {'item': stats.top_item})
        if stats.new_items:
            lines.append(ngettext('%(n)s new device in the inventory', '%(n)s new devices in the inventory',
                                  stats.new_items) % {'n': _n(stats.new_items)})
        cards.append(Card(
            key='equipment',
            kicker=pgettext('year in review', 'Equipment'),
            value=_n(stats.rentals),
            label=ngettext('rental', 'rentals', stats.rentals),
            lines=lines,
        ))

    if stats.room_hours:
        cards.append(Card(
            key='rooms',
            kicker=pgettext('year in review', 'Rooms'),
            value=_n(stats.room_hours),
            label=ngettext('hour in our rooms', 'hours in our rooms', stats.room_hours),
            lines=[_('Most often: %(room)s') % {'room': stats.top_room}] if stats.top_room else [],
        ))

    # The channel is on air day and night, so its months differ by the new films, not by airtime.
    months = list(stats.premiere_months) if any(stats.premiere_months) else None
    if months:
        best = max(range(12), key=lambda i: (months[i], -i))
        cards.append(Card(
            key='month',
            kicker=pgettext('year in review', 'Strongest month'),
            value=str(MONTHS[best + 1]),
            label=ngettext('%(n)s new film', '%(n)s new films', months[best]) % {'n': _n(months[best])},
            bars=months,
            highlight=best,
        ))

    summary = []
    if stats.premieres:
        summary.append(ngettext('%(n)s new film', '%(n)s new films', stats.premieres) % {'n': _n(stats.premieres)})
    if stats.airings:
        summary.append(_('%(time)s on air') % {'time': _hours(stats.airtime.total_seconds())})
    if stats.projects:
        summary.append(ngettext('%(n)s project', '%(n)s projects', stats.projects) % {'n': _n(stats.projects)})
    cards.append(Card(
        key='thanks',
        kicker=pgettext('year in review', 'Thank you'),
        title=_('Thank you, everybody!'),
        lines=summary + [_('See you in %(year)s.') % {'year': year + 1}],
    ))
    return cards
