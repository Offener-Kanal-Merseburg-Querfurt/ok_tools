"""Year in review: counting, cards, pictures, the personal page and the mail."""

from PIL import Image
from contributions.models import Contribution
from datetime import date
from datetime import datetime
from datetime import timedelta
from django.core import mail
from django.urls import reverse
from django.utils import timezone
from io import BytesIO
from licenses.models import License
from ok_tools.testing import TZ
from ok_tools.testing import create_license
from ok_tools.testing import create_user
from rueckblick.cards import build_cards
from rueckblick.models import Rueckblick
from rueckblick.models import RueckblickConfig
from rueckblick.selectors import recipients
from rueckblick.selectors import year_stats
from rueckblick.services.build import build
from rueckblick.services.build import names
from rueckblick.services.mail import send
from rueckblick.services.mail import send_all
from rueckblick.services.render import render_card
from unittest import mock
import pytest
import re
import zipfile


YEAR = 2025


def _film(user, license_dict, title, minutes=30, **extra):
    data = dict(license_dict, title=title, duration=timedelta(minutes=minutes))
    film = create_license(user.profile, data)
    if extra:
        License.objects.filter(pk=film.pk).update(**extra)
        film.refresh_from_db()
    return film


def _air(film, year, month, day=1):
    return Contribution.objects.create(
        license=film, broadcast_date=datetime(year, month, day, 20, tzinfo=TZ), live=False)


@pytest.fixture
def media(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    settings.SITE_BASE_URL = 'https://portal.example.org'
    return tmp_path


@pytest.fixture
def year_of_films(user, license_dict):
    """A new film (3 airings), an old one repeated (2), a screen board and a film not aired yet."""
    new = _film(user, license_dict, 'New film', minutes=30)
    for month in (3, 10, 10):
        _air(new, YEAR, month)
    old = _film(user, license_dict, 'Old film', minutes=60)
    _air(old, YEAR - 2, 5)
    _air(old, YEAR, 10, 2)
    _air(old, YEAR, 11)
    board = _film(user, license_dict, 'Screen board', is_screen_board=True)
    _air(board, YEAR, 4)
    _film(user, license_dict, 'Waiting film', confirmed=True,
          created_at=datetime(YEAR, 12, 1, 10, tzinfo=TZ))
    return user


@pytest.mark.django_db
def test_broadcasts_of_the_year_count_old_and_new_films(year_of_films):
    with mock.patch('django.utils.timezone.localdate', return_value=date(YEAR, 12, 20)):
        stats = year_stats(year_of_films, YEAR)
    assert stats.airings == 5                   # the screen board is no film
    assert stats.airtime == timedelta(minutes=3 * 30 + 2 * 60)
    assert stats.shows == 2
    assert stats.premieres == 1                 # the old film premiered two years before
    assert stats.older_shows == 1
    assert stats.repeats == 4
    assert stats.waiting == 1
    assert stats.premiere_titles == ['New film']
    assert stats.premiere_runtime == 30 * 60
    # Longest on air, not most often: 2 x 60 minutes beat 3 x 30.
    assert stats.top_show == 'Old film'
    assert stats.top_show_airtime == 2 * 60 * 60
    assert stats.months[9] == 3                 # October
    assert stats.month_airtime[9] == 30 + 30 + 60
    new, old = (License.objects.get(title=t) for t in ('New film', 'Old film'))
    assert stats.photo_licenses == [new.number]                # pictures of the new films only
    assert stats.photo_titles == ['New film']
    assert list(recipients(YEAR)) == [year_of_films]
    assert list(recipients(YEAR + 1)) == []


@pytest.mark.django_db
def test_scheduled_broadcasts_do_not_count_yet(user, license_dict):
    film = _film(user, license_dict, 'Planned')
    Contribution.objects.create(license=film, broadcast_date=timezone.now() + timedelta(minutes=5),
                                live=False)
    assert year_stats(user, (timezone.now() + timedelta(minutes=5)).year).airings == 0


@pytest.mark.django_db
def test_cards_without_numbers_are_left_out(year_of_films):
    keys = [card.key for card in build_cards(year_stats(year_of_films, YEAR), 'John')]
    assert keys == ['cover', 'premieres', 'airtime', 'hit', 'month', 'thanks']


@pytest.mark.parametrize('fmt, size', [('story', (1080, 1920)), ('wide', (1920, 1080))])
def test_cards_render_in_both_formats(fmt, size):
    from rueckblick.cards import Card

    card = Card(key='month', kicker='Your strongest month', value='October', label='3 broadcasts',
                bars=[0, 0, 1, 0, 0, 0, 0, 0, 0, 3, 1, 0], highlight=9)
    png = render_card(card, fmt, 'John Doe', YEAR, 'Offener Kanal Example', 'example.org')
    assert Image.open(BytesIO(png)).size == size


@pytest.mark.django_db
def test_build_keeps_pictures_out_of_the_public_media(year_of_films, media):
    review = build(year_of_films, YEAR)
    assert review.name == 'john doe'
    assert '.rueckblick' in review.folder.parts
    assert len(list(review.folder.glob('*.png'))) == 2 * len(review.cards)


@pytest.mark.django_db
def test_build_without_broadcasts_removes_an_old_review(user, media):
    Rueckblick.objects.create(user=user, year=YEAR)
    assert build(user, YEAR) is None
    assert not Rueckblick.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_personal_page_pictures_and_zip_open_with_the_link(client, year_of_films, media):
    review = build(year_of_films, YEAR)
    response = client.get(reverse('rueckblick:show', args=[review.token]))
    assert response.status_code == 200
    review.refresh_from_db()
    assert review.opened_at is not None

    picture = client.get(reverse('rueckblick:picture', args=[review.token, 'hit', 'wide']) + '?download=1')
    assert picture.status_code == 200
    assert 'attachment' in picture['Content-Disposition']
    assert client.get(reverse('rueckblick:picture', args=[review.token, 'rooms', 'wide'])).status_code == 404
    assert client.get(reverse('rueckblick:show', args=['0' * 32])).status_code == 404

    archive = client.get(reverse('rueckblick:archive', args=[review.token]))
    assert not reverse('rueckblick:archive', args=[review.token]).endswith('.zip')
    assert archive['Content-Disposition'] == f'attachment; filename="jahresrueckblick-{YEAR}.zip"'
    names = zipfile.ZipFile(BytesIO(archive.content)).namelist()
    assert f'jahresrueckblick-{YEAR}-01-cover-story.png' in names
    assert len(names) == 2 * len(review.cards)


@pytest.mark.django_db
def test_new_cards_get_a_new_picture_address(client, year_of_films, media):
    """A browser that kept the old cards loads the new ones after "Alle Karten erstellen"."""
    review = build(year_of_films, YEAR)
    url = reverse('rueckblick:show', args=[review.token])
    plain = reverse('rueckblick:picture', args=[review.token, 'cover', 'story'])
    before = re.search(re.escape(plain) + r'\?v=\d+', client.get(url).content.decode()).group()
    Rueckblick.objects.filter(pk=review.pk).update(rendered_at=review.rendered_at - timedelta(hours=1))
    after = re.search(re.escape(plain) + r'\?v=\d+', client.get(url).content.decode()).group()
    assert before != after
    assert client.get(after + '&download=1').status_code == 200


@pytest.mark.django_db
def test_dashboard_banner_only_while_open(client, year_of_films, media):
    review = build(year_of_films, YEAR)
    config = RueckblickConfig.get_config()
    config.year = YEAR
    config.save()
    client.force_login(year_of_films)

    assert client.get(reverse('dashboard')).context['year_in_review'] is None
    config.show_from = timezone.localdate() - timedelta(days=1)
    config.show_until = timezone.localdate() + timedelta(days=1)
    config.save()
    assert client.get(reverse('dashboard')).context['year_in_review'] == review
    assert client.get(reverse('rueckblick:mine'))['Location'] == reverse('rueckblick:show', args=[review.token])
    assert not config.banner_open(today=date(YEAR + 5, 1, 1))


@pytest.mark.django_db
def test_mail_links_the_page_and_a_test_mail_does_not_count(year_of_films, media):
    review = build(year_of_films, YEAR)
    send(review, to_email='staff@example.org')
    review.refresh_from_db()
    assert review.mailed_at is None
    assert mail.outbox[-1].to == ['staff@example.org']

    assert send_all(YEAR) == 1
    message = mail.outbox[-1]
    assert message.to == [year_of_films.email]
    for path in ('story/', 'wide/', 'alle/'):
        assert f'https://portal.example.org/jahresrueckblick/{review.token}/{path}' in message.body
    assert send_all(YEAR) == 0                  # nobody gets it twice


@pytest.mark.django_db
def test_mail_text_and_subject_come_from_the_settings(year_of_films, media):
    review = build(year_of_films, YEAR)
    config = RueckblickConfig.get_config()
    config.mail_subject = 'Dein {year}'
    config.mail_body = ('Moin {name}!\n\nHier: {story_url}\n\nFolgt uns: https://www.instagram.com/okmq/\n'
                        'Bleibt {unknown}\n')
    config.save()
    send(review, to_email='staff@example.org')
    message = mail.outbox[-1]
    assert message.subject == f'Dein {YEAR}'
    assert message.body == (f'Moin {names(year_of_films)[1]}!\n\n'
                            f'Hier: https://portal.example.org/jahresrueckblick/{review.token}/story/\n\n'
                            'Folgt uns: https://www.instagram.com/okmq/\nBleibt {unknown}\n')


@pytest.mark.django_db
def test_settings_show_the_standard_mail_and_keep_a_link_in_it(client, admin_user):
    config = RueckblickConfig.get_config()
    client.force_login(admin_user)
    url = reverse('admin:rueckblick_rueckblickconfig_change', args=[config.pk])
    form = client.get(url, secure=True).context['adminform'].form
    assert '{story_url}' in form.initial['mail_body'] and '{name}' in form.initial['mail_body']
    assert '{year}' in form.initial['mail_subject']

    data = {'year': YEAR, 'website': '', 'show_from': '', 'show_until': '',
            'mail_subject': 'Dein Jahr', 'mail_body': 'Hallo {name}, ohne Link.'}
    response = client.post(url, data, secure=True)
    assert response.status_code == 200 and 'mail_body' in response.context['adminform'].form.errors
    data['mail_body'] = 'Hallo {name}: {zip_url}'
    assert client.post(url, data, secure=True).status_code == 302
    config.refresh_from_db()
    assert config.mail_body == 'Hallo {name}: {zip_url}'


@pytest.mark.django_db
def test_admin_makes_the_cards_of_one_person_and_mails_them(client, admin_user, year_of_films, media,
                                                             settings):
    settings.SITE_BASE_URL = 'https://portal.example.org'
    config = RueckblickConfig.get_config()
    config.year = YEAR
    config.save()
    client.force_login(admin_user)
    url = reverse('admin:rueckblick_rueckblick_build_one')
    page = client.get(url, secure=True)
    assert page.status_code == 200
    assert [c[0] for c in page.context['choices']] == [year_of_films.pk]

    response = client.post(url, {'user': admin_user.pk}, secure=True)   # no broadcast: refused
    assert response.status_code == 302 and not Rueckblick.objects.exists()

    response = client.post(url, {'user': year_of_films.pk, 'send': '1'}, secure=True)
    review = Rueckblick.objects.get(user=year_of_films, year=YEAR)
    assert response.url == reverse('admin:rueckblick_rueckblick_change', args=[review.pk])
    assert review.rendered_at and review.mailed_at
    assert mail.outbox[-1].to == [year_of_films.email]


@pytest.mark.django_db
def test_admin_buttons_start_the_background_jobs(client, admin_user, year_of_films, media):
    build(year_of_films, YEAR)
    config = RueckblickConfig.get_config()
    config.year = YEAR
    config.save()
    client.force_login(admin_user)
    changelist = client.get(reverse('admin:rueckblick_rueckblick_changelist'), secure=True)
    assert changelist.status_code == 200
    assert changelist.context['review_unmailed'] == 1

    with mock.patch('rueckblick.tasks.build_all_task.delay') as build_all, \
            mock.patch('rueckblick.tasks.send_all_task.delay') as send_all_delay:
        assert client.get(reverse('admin:rueckblick_rueckblick_build_all'), secure=True).status_code == 403
        client.post(reverse('admin:rueckblick_rueckblick_build_all'), secure=True)
        client.post(reverse('admin:rueckblick_rueckblick_send_all'), secure=True)
    build_all.assert_called_once_with(YEAR)
    send_all_delay.assert_called_once_with(YEAR)


@pytest.mark.django_db
def test_a_user_of_another_year_gets_no_mail(media, user_dict, license_dict):
    other = create_user(dict(user_dict, email='other@example.org'))
    _air(_film(other, license_dict, 'Film'), YEAR - 1, 6)
    assert build(other, YEAR) is None
    assert send_all(YEAR) == 0


@pytest.mark.django_db
def test_media_library_views_make_a_card(year_of_films):
    License.objects.filter(title='New film').update(mediathek_url='https://lokalmedial.de/w/abc')
    License.objects.filter(title='Old film').update(mediathek_url='https://lokalmedial.de/w/def')
    views = {'https://lokalmedial.de/w/abc': {'views': 80}, 'https://lokalmedial.de/w/def': {'views': 20}}
    stats = year_stats(year_of_films, YEAR, fetch_views=views.get)
    assert (stats.views, stats.viewed_films, stats.top_viewed) == (100, 2, 'New film')
    card = next(c for c in build_cards(stats, 'John') if c.key == 'mediathek')
    assert card.value == '100'
    assert card.label == 'views'                # views so far, not only of the year

    unreadable = year_stats(year_of_films, YEAR, fetch_views=lambda url: None)
    assert unreadable.views == 0
    assert 'mediathek' not in [c.key for c in build_cards(unreadable, 'John')]


@pytest.mark.django_db
def test_film_pictures_go_on_the_new_films_card(year_of_films, media):
    frame = Image.new('RGB', (1280, 720), (200, 60, 60))
    with mock.patch('rueckblick.services.media.film_photo', return_value=frame) as photo:
        review = build(year_of_films, YEAR)
    assert photo.call_count == 1                # one new film: one picture
    stats = year_stats(year_of_films, YEAR)
    cards = {c.key: c for c in build_cards(stats, 'John', photos=1)}
    assert [k for k, c in cards.items() if c.pictures] == ['premieres']
    assert not any('New film' in line for line in cards['premieres'].lines)   # the title is under the picture
    # The red frame is on the new-films card, not on the cover.
    for fmt in ('story', 'wide'):
        reds = [p for p in Image.open(review.picture('premieres', fmt)).convert('RGB').getdata() if p == (200, 60, 60)]
        assert len(reds) > 10000
        assert (200, 60, 60) not in Image.open(review.picture('cover', fmt)).convert('RGB').getdata()


@pytest.mark.django_db
def test_without_new_films_the_programmes_longest_on_air_get_the_pictures(year_of_films):
    License.objects.filter(title='New film').delete()
    stats = year_stats(year_of_films, YEAR)
    assert stats.premieres == 0 and stats.photo_titles == ['Old film']
    cards = build_cards(stats, 'John', photos=1)
    assert [c.key for c in cards if c.pictures] == ['airtime']


def test_new_films_with_pictures_have_no_and_more_line():
    """The big number is the total; "and 24 more" next to two pictures read as 26 + 24."""
    from rueckblick.selectors import YearStats

    titles = ['Film %s' % i for i in range(26)]
    stats = YearStats(year=YEAR, airings=30, premieres=26, premiere_titles=titles, premiere_runtime=3600)
    with_pictures = {c.key: c for c in build_cards(stats, 'John', photos=2)}['premieres']
    assert with_pictures.value == '26' and with_pictures.pictures
    assert not any('more' in line for line in with_pictures.lines)
    without = {c.key: c for c in build_cards(stats, 'John', photos=0)}['premieres']
    assert any('more' in line for line in without.lines)   # after a list of titles it still says how many follow


@pytest.mark.parametrize('fmt', ['story', 'wide'])
def test_two_pictures_with_long_titles_fit(fmt):
    from rueckblick.cards import Card

    card = Card(key='premieres', kicker='New on air', value='5', label='new films',
                lines=['2 h 10 min of new programme'], pictures=True)
    pictures = [(Image.new('RGB', (1920, 1080), (200, 60, 60)), 'A very long title ' * 6),
                (Image.new('RGB', (640, 480), (60, 200, 60)), 'Short')]
    png = render_card(card, fmt, 'John Doe', YEAR, 'Offener Kanal Example', 'example.org', pictures=pictures)
    image = Image.open(BytesIO(png)).convert('RGB')
    assert image.size == ((1080, 1920) if fmt == 'story' else (1920, 1080))
    colours = set(image.getdata())
    assert (200, 60, 60) in colours and (60, 200, 60) in colours


def test_media_library_links_and_dull_frames():
    from rueckblick.services.media import _score
    from rueckblick.services.media import _video_api

    assert _video_api('https://lokalmedial.de/w/dv71KHPbtoTzH47uS79bEA') == (
        'https://lokalmedial.de', 'dv71KHPbtoTzH47uS79bEA')
    assert _video_api('https://lokalmedial.de/videos/watch/1a2b-3c') == ('https://lokalmedial.de', '1a2b-3c')
    assert _video_api('nonsense') is None
    assert _score(Image.new('RGB', (64, 36), (0, 0, 0))) == 0      # black fade
    assert _score(Image.new('RGB', (64, 36), (128, 128, 128))) == 0  # flat grey: no contrast


@pytest.mark.django_db
def test_story_and_wide_links_keep_to_one_format(client, year_of_films, media):
    review = build(year_of_films, YEAR)
    story = client.get(reverse('rueckblick:story', args=[review.token]))
    assert story.status_code == 200
    assert b'class="full"' in story.content
    assert reverse('rueckblick:picture', args=[review.token, 'cover', 'story']).encode() in story.content
    wide = client.get(reverse('rueckblick:wide', args=[review.token]))
    assert reverse('rueckblick:picture', args=[review.token, 'cover', 'wide']).encode() in wide.content
    assert b'class="full"' not in wide.content


@pytest.mark.django_db
def test_a_peertube_export_gives_the_numbers_of_the_year(year_of_films, media):
    import json
    from django.core.management import call_command
    from rueckblick.services.media import video_uuid

    new_id = '9a4d2b1e-0f3c-4c55-8f6e-1b2c3d4e5f60'
    short = video_uuid('https://lokalmedial.de/videos/watch/' + new_id)
    assert short == new_id
    # /w/<short id> is the same UUID written in PeerTube's base 58.
    alphabet = '123456789abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ'
    number, digits = int(new_id.replace('-', ''), 16), ''
    while number:
        number, rest = divmod(number, 58)
        digits = alphabet[rest] + digits
    License.objects.filter(title='New film').update(mediathek_url='https://lokalmedial.de/w/' + digits)
    License.objects.filter(title='Old film').update(mediathek_url='https://lokalmedial.de/w/3' + digits[1:])

    export = media / 'export.json'
    export.write_text(json.dumps({'year': YEAR, 'videos': [
        {'uuid': new_id, 'viewers': 40, 'watch_seconds': 3 * 3600, 'completed': 12}]}))
    call_command('rueckblick_mediathek', YEAR, str(export))

    with mock.patch('rueckblick.services.media.film_photo', return_value=None):
        review = build(year_of_films, YEAR)
    stats = review.stats
    assert (stats['views'], stats['watch_seconds'], stats['completed']) == (40, 3 * 3600, 12)
    assert stats['viewed_films'] == 2           # the old film was not watched this year
    assert (review.folder.parent / 'mediathek.json').exists()    # kept when cards are made again

    from rueckblick.services.media import library_numbers
    stats = year_stats(year_of_films, YEAR, fetch_views=library_numbers(YEAR))
    card = next(c for c in build_cards(stats, 'John') if c.key == 'mediathek')
    assert card.value == '40' and card.label == f'views in {YEAR}'
    assert card.lines[:2] == ['3 h watched', '12 times watched to the end']


# --- the channel's own year -------------------------------------------------------------

@pytest.fixture
def channel_year(year_of_films, user, license_dict, user_dict):
    """The films above plus a guest film, a project, two reels, members and a rental-free year."""
    from austausch.models import ExchangeImport
    from austausch.models import ExchangeItem
    from austausch.models import ExportedLicense
    from media_files.models import StorageLocation
    from media_files.models import VideoFile
    from projects.models import Project
    from projects.models import ProjectLeader
    from registration.models import Profile

    guest = _film(user, license_dict, 'Guest film', minutes=20)
    _air(guest, YEAR, 6)
    from licenses.models import Category
    from inventory.models import InventoryItem
    from inventory.models import Location

    visitor = create_user(dict(user_dict, email='visitor@example.org'))
    magazine = _film(visitor, license_dict, 'Guest magazine', minutes=45,
                     category=Category.objects.get_or_create(name='Gastbeitrag')[0], is_live=True)
    _air(magazine, YEAR, 7)
    _air(magazine, YEAR, 7, 2)
    from registration.models import MediaAuthority
    from registration.models import OrganizationConfig

    config = OrganizationConfig.get_config()
    config.media_authority = user.profile.media_authority          # "we"
    config.save()
    neighbour = create_user(dict(user_dict, email='neighbour@example.org'))
    Profile.objects.filter(okuser=neighbour).update(
        media_authority=MediaAuthority.objects.create(name='OK Nachbarstadt'))
    _air(_film(neighbour, license_dict, 'Film of another channel', minutes=90), YEAR, 8)
    store = Location.objects.create(name='Lager')
    for day, count in ((date(YEAR, 5, 20), 101), (date(YEAR, 8, 1), 3)):   # the first import, then purchases
        for i in range(count):
            InventoryItem.objects.create(inventory_number=f'{day}-{i}', description='Kabel', location=store)
        InventoryItem.objects.filter(date_added=timezone.localdate()).update(date_added=day)   # auto_now_add
    item = ExchangeItem.objects.create(contribution_id=1, filename='g.mp4', file_path='/g.mp4', file_type='video')
    ExchangeImport.objects.create(exchange_item=item, status='completed', license=guest,
                                  completed_at=datetime(YEAR, 6, 1, tzinfo=TZ))
    ExportedLicense.objects.create(license_number=4711)
    ExportedLicense.objects.update(first_exported_at=datetime(YEAR, 2, 1, tzinfo=TZ))

    leader = ProjectLeader.objects.create(name='Leader')
    Project.objects.create(title='Workshop', date=date(YEAR, 5, 4), external_venue=True,
                           jugendmedienschutz=False, project_leader=leader, duration=timedelta(hours=3),
                           tn_7_bis_10=4, tn_11_bis_14=12, tn_19_bis_34=2)
    Project.objects.create(title='Last year', date=date(YEAR - 1, 5, 4), external_venue=False,
                           jugendmedienschutz=False, project_leader=leader, tn_11_bis_14=99)

    storage = StorageLocation.objects.create(name='Preview', path='/tmp/')
    for number, day in ((101, 3), (102, 4)):
        VideoFile.objects.create(number=number, filename=f'{number}_Reel_25010{day}.mp4', storage_location=storage,
                                 file_path=f'{number}_Reel.mp4', last_modified=datetime(YEAR, 1, day, tzinfo=TZ))
    VideoFile.objects.create(number=103, filename='103_film.mp4', storage_location=storage,
                             file_path='103_film.mp4', last_modified=datetime(YEAR, 1, 5, tzinfo=TZ))

    Profile.objects.filter(okuser=user).update(created_at=datetime(YEAR, 3, 1, tzinfo=TZ), verified=True,
                                               member=True)
    unverified = create_user(dict(user_dict, email='new@example.org'))
    Profile.objects.filter(okuser=unverified).update(created_at=datetime(YEAR, 4, 1, tzinfo=TZ), verified=False)
    return user


@pytest.mark.django_db
def test_channel_numbers_come_from_all_modules(channel_year):
    from rueckblick.selectors import channel_stats

    stats = channel_stats(YEAR, library={'views': 1200, 'watch_seconds': 7200, 'completed': 300,
                                         'videos': 2, 'top_title': 'New film', 'top_views': 900})
    assert stats.producers == 1
    assert stats.new_profiles == 1               # only verified profiles count
    assert stats.new_members == 1
    assert stats.airings == 5                    # guest films are no production of the channel
    assert stats.premieres == 1
    assert stats.live == 0 and stats.waiting == 0             # 2025 is over: no queue of today
    for title in ('Guest magazine', 'Film of another channel'):
        assert title not in stats.premiere_titles and stats.top_show != title
    assert stats.new_items == 3                  # without the day of the first import
    assert stats.guest_films == 1 and stats.exported == 1
    assert stats.projects == 1 and stats.participants == 18 and stats.project_hours == 3
    assert (stats.top_age, stats.top_age_count) == ('11–14', 12)
    assert stats.projects_outside == 1
    assert (stats.reels, stats.reel_films) == (2, 2)
    assert stats.views == 1200 and stats.top_viewed == 'New film'


@pytest.mark.django_db
def test_channel_cards(channel_year, media):
    from rueckblick.cards import build_channel_cards
    from rueckblick.selectors import channel_stats

    cards = build_channel_cards(channel_stats(YEAR), photos=0)
    keys = [card.key for card in cards]
    exchange = cards[keys.index('exchange')]
    assert exchange.value == '1'                     # what the channel gave comes first
    assert 'passed on' in exchange.label and 'taken over' in exchange.lines[0]
    assert keys == ['cover', 'people', 'premieres', 'airtime', 'licenses', 'projects', 'reels', 'exchange',
                    'month', 'thanks']


@pytest.mark.django_db
def test_channel_page_only_for_staff_until_public(client, channel_year, media, user_dict):
    from rueckblick.services.build import build_channel

    review = build_channel(YEAR)
    assert (review.folder / 'cover-story.png').exists()
    show = reverse('rueckblick:show', args=[review.token])
    plain = reverse('rueckblick:channel', args=[YEAR])
    picture = reverse('rueckblick:picture', args=[review.token, 'cover', 'wide'])
    assert client.get(show).status_code == 404
    assert client.get(plain).status_code == 404
    assert client.get(picture).status_code == 404

    staff = create_user(dict(user_dict, email='staff@example.org'), is_staff=True)
    client.force_login(staff)
    assert client.get(show).status_code == 200
    archive = client.get(reverse('rueckblick:archive', args=[review.token]))
    assert archive['Content-Disposition'] == f'attachment; filename="kanal-jahresrueckblick-{YEAR}.zip"'
    client.logout()

    review.public = True
    review.save()
    page = client.get(plain)
    assert page.status_code == 200
    assert 'noindex' not in page.content.decode()
    assert client.get(picture).status_code == 200
    assert client.get(reverse('rueckblick:channel_story', args=[YEAR])).status_code == 200


@pytest.mark.django_db
def test_channel_admin_shows_the_button_and_the_cards(client, channel_year, media, user_dict):
    from rueckblick.services.build import build_channel
    from unittest import mock

    review = build_channel(YEAR)
    admin = create_user(dict(user_dict, email='admin@example.org'), is_staff=True)
    admin.is_superuser = True
    admin.save()
    client.force_login(admin)
    page = client.get(reverse('admin:rueckblick_kanalrueckblick_changelist')).content.decode()
    assert reverse('admin:rueckblick_kanalrueckblick_build') in page
    detail = client.get(reverse('admin:rueckblick_kanalrueckblick_change', args=[review.pk])).content.decode()
    assert detail.count('cover-wide.png?v=') == 2          # the picture and its link
    with mock.patch('rueckblick.tasks.build_channel_task.delay') as delay:
        client.post(reverse('admin:rueckblick_kanalrueckblick_build'))
    delay.assert_called_once()


# --- a channel that does not keep its broadcasts in OK-Tools ---------------------------

@pytest.fixture
def without_broadcasts():
    config = RueckblickConfig.get_config()
    config.year = YEAR
    config.count_broadcasts = False
    config.save()
    return config


def _released(user, license_dict, title, month, minutes=30, confirmed=True):
    return _film(user, license_dict, title, minutes=minutes, confirmed=confirmed,
                 created_at=datetime(YEAR, month, 5, 10, tzinfo=TZ))


def _rental(user, month):
    from rental.models import RentalRequest

    start = datetime(YEAR, month, 3, 9, tzinfo=TZ)
    return RentalRequest.objects.create(
        user=user, created_by=user, project_name='Dreh', purpose='Film',
        requested_start_date=start, requested_end_date=start + timedelta(days=2),
        rental_type='equipment', status='returned')


@pytest.mark.django_db
def test_without_broadcasts_new_films_are_the_releases_of_the_year(user, license_dict):
    _released(user, license_dict, 'Spring film', 3, minutes=20)
    _released(user, license_dict, 'Long film', 3, minutes=90)
    _released(user, license_dict, 'Autumn film', 10)
    _released(user, license_dict, 'Not confirmed', 4, confirmed=False)
    _film(user, license_dict, 'Last year', confirmed=True, created_at=datetime(YEAR - 1, 6, 1, tzinfo=TZ))
    old = _film(user, license_dict, 'Old film aired', confirmed=True,
                created_at=datetime(YEAR - 3, 1, 1, tzinfo=TZ))
    _air(old, YEAR, 5)                           # broadcasts are not counted at all

    stats = year_stats(user, YEAR, broadcasts=False)
    assert stats.airings == 0 and stats.airtime == timedelta(0) and not stats.top_show
    assert stats.premieres == 3
    assert stats.premiere_titles == ['Spring film', 'Long film', 'Autumn film']
    assert stats.premiere_runtime == (20 + 90 + 30) * 60
    assert stats.premiere_months[2] == 2 and stats.premiere_months[9] == 1
    assert stats.photo_titles[0] == 'Long film'                  # the longest new film first

    keys = [card.key for card in build_cards(stats, 'John')]
    assert keys == ['cover', 'premieres', 'month', 'thanks']
    month = build_cards(stats, 'John')[2]
    assert month.value == 'March' and '2' in month.label and month.bars[2] == 2


@pytest.mark.django_db
def test_without_broadcasts_a_new_film_or_a_rental_brings_cards(user, license_dict, user_dict, media,
                                                                 without_broadcasts):
    renter = create_user(dict(user_dict, email='renter@example.org'))
    aired_only = create_user(dict(user_dict, email='aired@example.org'))
    nothing = create_user(dict(user_dict, email='nothing@example.org'))
    _released(user, license_dict, 'New film', 6)
    _rental(renter, 8)
    draft = _rental(nothing, 8)
    type(draft).objects.filter(pk=draft.pk).update(status='draft')   # never issued
    old = _film(aired_only, license_dict, 'Old film', confirmed=True,
                created_at=datetime(YEAR - 2, 1, 1, tzinfo=TZ))
    _air(old, YEAR, 4)

    assert set(recipients(YEAR, broadcasts=False)) == {user, renter}
    assert list(recipients(YEAR)) == [aired_only]                # counting broadcasts as before

    from rueckblick.services.build import build_all

    assert build_all(YEAR) == 2
    film_review = Rueckblick.objects.get(user=user)
    assert [c['key'] for c in film_review.cards] == ['cover', 'premieres', 'month', 'thanks']
    rental_review = Rueckblick.objects.get(user=renter)
    assert [c['key'] for c in rental_review.cards] == ['cover', 'equipment', 'thanks']
    assert build(aired_only, YEAR, without_broadcasts) is None


@pytest.mark.django_db
def test_without_broadcasts_the_admin_offers_people_with_new_films(client, admin_user, user, license_dict,
                                                                   media, without_broadcasts):
    _released(user, license_dict, 'New film', 6)
    client.force_login(admin_user)
    page = client.get(reverse('admin:rueckblick_rueckblick_build_one'), secure=True)
    assert [c[0] for c in page.context['choices']] == [user.pk]
    assert 'new film, a rental or a room booking' in page.content.decode()
    client.post(reverse('admin:rueckblick_rueckblick_build_one'), {'user': user.pk}, secure=True)
    assert Rueckblick.objects.get(user=user).stats['premieres'] == 1
    listing = client.get(reverse('admin:rueckblick_rueckblick_changelist'), secure=True)
    assert 'New films' in listing.content.decode()


@pytest.mark.django_db
def test_without_broadcasts_the_channel_counts_releases(channel_year, license_dict, media, without_broadcasts):
    from rueckblick.cards import build_channel_cards
    from rueckblick.selectors import channel_stats

    _released(channel_year, license_dict, 'Released film', 9)
    stats = channel_stats(YEAR, broadcasts=False)
    assert stats.airings == 0 and stats.producers == 0 and stats.live == 0
    assert stats.premiere_titles == ['Released film', 'Waiting film']    # guest films stay out
    keys = [card.key for card in build_channel_cards(stats, photos=0)]
    assert 'airtime' not in keys and 'licenses' not in keys
    assert keys[:3] == ['cover', 'people', 'premieres'] and 'month' in keys


@pytest.mark.django_db
def test_without_broadcasts_a_release_with_video_counts_before_confirmation(user, license_dict):
    from media_files.models import StorageLocation
    from media_files.models import VideoFile

    with_video = _released(user, license_dict, 'Delivered, not confirmed', 5, confirmed=False)
    _released(user, license_dict, 'Empty request', 5, confirmed=False)
    storage = StorageLocation.objects.create(name='Archiv', path='/tmp/')
    VideoFile.objects.create(number=with_video.number, filename=f'{with_video.number}.mp4',
                             storage_location=storage, file_path=f'{with_video.number}.mp4', is_available=True)

    stats = year_stats(user, YEAR, broadcasts=False)
    assert stats.premiere_titles == ['Delivered, not confirmed']
    assert list(recipients(YEAR, broadcasts=False)) == [user]


@pytest.mark.django_db
def test_cards_only_for_people_of_the_own_channel(user, license_dict, user_dict):
    from registration.models import MediaAuthority
    from registration.models import OrganizationConfig
    from registration.models import Profile

    visitor = create_user(dict(user_dict, email='visitor@example.org'))
    Profile.objects.filter(okuser=visitor).update(
        media_authority=MediaAuthority.objects.create(name='OK Nachbarstadt'))
    for person in (user, visitor):
        _air(_film(person, license_dict, f'Film of {person.email}'), YEAR, 3)
        _released(person, license_dict, f'New of {person.email}', 4)
    assert set(recipients(YEAR)) == {user, visitor}             # no own channel set: everybody

    config = OrganizationConfig.get_config()
    config.media_authority = user.profile.media_authority
    config.save()
    assert list(recipients(YEAR)) == [user]
    assert list(recipients(YEAR, broadcasts=False)) == [user]
