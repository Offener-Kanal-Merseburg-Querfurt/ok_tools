"""Make a user's review: count, build the cards, render and keep the pictures."""

from ..cards import build_cards
from ..cards import build_channel_cards
from ..models import KanalRueckblick
from ..models import Rueckblick
from ..models import RueckblickConfig
from ..selectors import channel_stats
from ..selectors import guest_films
from ..selectors import has_cards
from ..selectors import recipients
from ..selectors import year_stats
from . import media
from .render import FORMATS
from .render import render_card
from django.conf import settings
from django.utils import timezone
from django.utils import translation
from django.utils.dates import MONTHS
from io import BytesIO
import logging
import shutil
import zipfile


logger = logging.getLogger('django')


def language() -> str:
    """Return the installation's language; cards and mails are made in it."""
    return (getattr(settings, 'LANGUAGE_CODE', 'de') or 'de').split('-')[0]


def names(user):
    """``(full name, first name)`` from the profile, the mail address as a fallback."""
    profile = getattr(user, 'profile', None)
    first = (getattr(profile, 'first_name', '') or '').strip()
    last = (getattr(profile, 'last_name', '') or '').strip()
    full = ' '.join(filter(None, [first, last])) or user.email or str(user)
    return full, first or full


def organization_name() -> str:
    """Name of the channel for the cards, without the legal form."""
    try:
        from registration.models import OrganizationConfig

        name = OrganizationConfig.objects.values_list('name', flat=True).first() or ''
    except Exception:
        name = ''
    for suffix in (' e.V.', ' e. V.', ' gGmbH', ' GmbH'):
        name = name.removesuffix(suffix)
    return name.strip()


PHOTOS = 2      # film pictures per review, side by side like a year recap


def film_photos(stats) -> list:
    """Return up to two ``(picture, title)`` of different films, longest on air first."""
    photos = []
    for number, title in zip(stats.photo_licenses, stats.photo_titles):
        try:
            photo = media.film_photo(number)
        except Exception:
            logger.exception('Year in review: no picture of release %s', number)
            photo = None
        if photo is not None:
            photos.append((photo, title))
        if len(photos) == PHOTOS:
            break
    return photos


def build(user, year: int, config=None, fetch_views=None):
    """Count, render and store the review; None (and nothing kept) when the year has nothing to show."""
    config = config or RueckblickConfig.get_config()
    stats = year_stats(user, year, fetch_views=fetch_views or media.library_numbers(year),
                       broadcasts=config.count_broadcasts)
    existing = Rueckblick.objects.filter(user=user, year=year).first()
    if not has_cards(stats, config.count_broadcasts):
        if existing:
            shutil.rmtree(existing.folder, ignore_errors=True)
            existing.delete()
        return None

    full, first = names(user)
    review = existing or Rueckblick(user=user, year=year)
    review.name = full
    review.stats = stats.as_dict()
    review.save()

    organization = organization_name()
    website = config.website_label()
    photos = film_photos(stats)
    with translation.override(language()):
        cards = build_cards(stats, first, photos=len(photos))
        letters = ''.join(str(MONTHS[i])[0] for i in range(1, 13))
        shutil.rmtree(review.folder, ignore_errors=True)
        review.folder.mkdir(parents=True, exist_ok=True)
        for card in cards:
            for fmt in FORMATS:
                review.picture(card.key, fmt).write_bytes(
                    render_card(card, fmt, full, year, organization, website, month_letters=letters,
                                pictures=photos if card.pictures else None))

    review.cards = [{'key': card.key, 'text': card_text(card)} for card in cards]
    review.rendered_at = timezone.now()
    review.save(update_fields=['cards', 'rendered_at'])
    return review


def build_channel(year: int, config=None):
    """Count and render the channel's own year; the review is kept even without numbers."""
    config = config or RueckblickConfig.get_config()
    stats = channel_stats(year, library=media.channel_library(year, skip=guest_films()),
                          broadcasts=config.count_broadcasts)
    review = KanalRueckblick.objects.filter(year=year).first() or KanalRueckblick(year=year)
    review.stats = stats.as_dict()
    review.save()

    organization = organization_name()
    website = config.website_label()
    photos = film_photos(stats) if stats.premieres else []
    with translation.override(language()):
        from django.utils.translation import pgettext

        heading = pgettext('year in review', 'Year in review')
        cards = build_channel_cards(stats, photos=len(photos))
        letters = ''.join(str(MONTHS[i])[0] for i in range(1, 13))
        shutil.rmtree(review.folder, ignore_errors=True)
        review.folder.mkdir(parents=True, exist_ok=True)
        for card in cards:
            for fmt in FORMATS:
                review.picture(card.key, fmt).write_bytes(
                    render_card(card, fmt, str(heading), year, organization, website, month_letters=letters,
                                pictures=photos if card.pictures else None))

    review.cards = [{'key': card.key, 'text': card_text(card)} for card in cards]
    review.rendered_at = timezone.now()
    review.save(update_fields=['cards', 'rendered_at'])
    return review


def card_text(card) -> str:
    """Return what a card says as one line (alternative text of the picture)."""
    parts = [card.kicker, card.title, f'{card.value} {card.label}'.strip(), *card.lines]
    return ' – '.join(part for part in parts if part)


def build_all(year: int) -> int:
    """Reviews for everybody who gets cards for the year; returns how many were made."""
    config = RueckblickConfig.get_config()
    fetch_views = media.library_numbers(year)      # the export is read once
    made = 0
    for user in recipients(year, broadcasts=config.count_broadcasts):
        try:
            if build(user, year, config, fetch_views):
                made += 1
        except Exception:
            logger.exception('Year in review %s for user %s failed', year, user.pk)
    return made


def zip_bytes(review) -> bytes:
    """All pictures of a review in one ZIP, numbered in the order of the cards."""
    out = BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as archive:
        for number, card in enumerate(review.cards, 1):
            for fmt in FORMATS:
                path = review.picture(card['key'], fmt)
                if path.exists():
                    archive.write(path, download_name(review, number, card['key'], fmt))
    return out.getvalue()


def file_prefix(review) -> str:
    """'jahresrueckblick-2026' or, for the channel, 'kanal-jahresrueckblick-2026'."""
    channel = 'kanal-' if isinstance(review, KanalRueckblick) else ''
    return f'{channel}jahresrueckblick-{review.year}'


def download_name(review, number: int, key: str, fmt: str) -> str:
    """'jahresrueckblick-2026-02-airings-story.png'."""
    return f'{file_prefix(review)}-{number:02d}-{key}-{fmt}.png'
