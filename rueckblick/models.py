"""Year in review: the settings and one stored review per user and year."""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from pathlib import Path
from urllib.parse import urlparse
import uuid


def _current_year():
    return timezone.localdate().year


class RueckblickConfig(models.Model):
    """Which year is reviewed and when the dashboard shows it (singleton)."""

    year = models.PositiveSmallIntegerField(
        default=_current_year,
        verbose_name=_('Year'),
        help_text=_('The year the cards are made for. Next year simply enter the new year.'),
    )
    show_from = models.DateField(
        null=True, blank=True,
        verbose_name=_('On the dashboard from'),
        help_text=_('From this day users with a review see a banner on their dashboard. '
                    'Empty: no banner.'),
    )
    show_until = models.DateField(
        null=True, blank=True,
        verbose_name=_('On the dashboard until'),
    )
    website = models.CharField(
        max_length=100, blank=True,
        verbose_name=_('Website on the cards'),
        help_text=_('Shown at the bottom of every card, e.g. okmq.de. '
                    'Empty: taken from the organization settings.'),
    )
    count_broadcasts = models.BooleanField(
        default=True,
        verbose_name=_('Count broadcasts'),
        help_text=_('Off for a channel that does not keep its broadcasts in OK-Tools: new films are then '
                    'the releases made in the year that are confirmed or have a video, there are no cards '
                    'about time on air, and everybody with a new film, a rental or a room booking in the '
                    'year gets cards.'),
    )
    mail_subject = models.CharField(
        max_length=200, blank=True,
        verbose_name=_('Subject of the mail'),
        help_text=_('Empty: the standard subject. Placeholders as in the text.'),
    )
    mail_body = models.TextField(
        blank=True,
        verbose_name=_('Text of the mail'),
        help_text=_('The whole mail, freely editable; links may be written into it. Placeholders: '
                    '{name} first name, {year}, {organization}, {story_url} 9:16 for the phone, '
                    '{wide_url} 16:9, {zip_url} all cards as ZIP, {page_url} page with format choice. '
                    'At least one of the links must stay in. Empty: the standard text.'),
    )

    class Meta:
        """Names in the admin."""

        verbose_name = _('Year in review settings')
        verbose_name_plural = _('Year in review settings')

    def __str__(self):
        """Return a short label for lists."""
        return str(_('Year in review settings'))

    @classmethod
    def get_config(cls):
        """Return the singleton, creating it if needed."""
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj

    def banner_open(self, today=None) -> bool:
        """Whether the dashboard banner is shown today."""
        today = today or timezone.localdate()
        if not self.show_from or today < self.show_from:
            return False
        return not self.show_until or today <= self.show_until

    def website_label(self) -> str:
        """'okmq.de' from the setting or the organization's website."""
        if self.website:
            return self.website.strip()
        try:
            from registration.models import OrganizationConfig

            url = OrganizationConfig.objects.values_list('website', flat=True).first() or ''
        except Exception:
            url = ''
        host = urlparse(url).netloc or url
        return host.removeprefix('www.')


class Rueckblick(models.Model):
    """One user's review of one year: the numbers and the rendered cards."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='rueckblicke',
        verbose_name=_('User'))
    year = models.PositiveSmallIntegerField(verbose_name=_('Year'), db_index=True)
    token = models.CharField(max_length=32, unique=True, editable=False)
    name = models.CharField(max_length=200, blank=True, verbose_name=_('Name on the cards'))
    stats = models.JSONField(default=dict, blank=True, verbose_name=_('Numbers'))
    cards = models.JSONField(default=list, blank=True, verbose_name=_('Cards'))
    rendered_at = models.DateTimeField(null=True, blank=True, verbose_name=_('Rendered at'))
    mailed_at = models.DateTimeField(null=True, blank=True, verbose_name=_('Mailed at'))
    opened_at = models.DateTimeField(null=True, blank=True, verbose_name=_('First opened at'))

    class Meta:
        """Names in the admin."""

        verbose_name = _('Year in review')
        verbose_name_plural = _('Year in review')
        ordering = ['-year', 'name']
        constraints = [
            models.UniqueConstraint(fields=['user', 'year'], name='rueckblick_one_per_user_and_year'),
        ]

    def __str__(self):
        """Return a short label for lists."""
        return f'{self.name or self.user} {self.year}'

    def save(self, *args, **kwargs):
        """Give a new review its random token."""
        if not self.token:
            self.token = uuid.uuid4().hex
        super().save(*args, **kwargs)

    @property
    def folder(self) -> Path:
        """Where the pictures are kept: outside the public media (nginx refuses dot folders)."""
        return Path(settings.MEDIA_ROOT) / '.rueckblick' / str(self.year) / self.token

    def picture(self, key: str, fmt: str) -> Path:
        """Path of one card picture."""
        return self.folder / f'{key}-{fmt}.png'


class KanalRueckblick(models.Model):
    """The channel's own year: its numbers and cards, for staff and, once released, for everybody."""

    year = models.PositiveSmallIntegerField(unique=True, verbose_name=_('Year'))
    token = models.CharField(max_length=32, unique=True, editable=False)
    stats = models.JSONField(default=dict, blank=True, verbose_name=_('Numbers'))
    cards = models.JSONField(default=list, blank=True, verbose_name=_('Cards'))
    rendered_at = models.DateTimeField(null=True, blank=True, verbose_name=_('Rendered at'))
    public = models.BooleanField(
        default=False, verbose_name=_('Public'),
        help_text=_('Anybody can open the page /jahresrueckblick/kanal/<year>/ without logging in, '
                    'e.g. linked from the website. Otherwise only staff see it.'))

    class Meta:
        """Names in the admin."""

        verbose_name = _("Channel's year in review")
        verbose_name_plural = _("Channel's year in review")
        ordering = ['-year']

    def __str__(self):
        """Return a short label for lists."""
        return f'{_("Channel")} {self.year}'

    def save(self, *args, **kwargs):
        """Give a new review its random token."""
        if not self.token:
            self.token = uuid.uuid4().hex
        super().save(*args, **kwargs)

    @property
    def folder(self) -> Path:
        """Where the pictures are kept, next to the personal ones."""
        return Path(settings.MEDIA_ROOT) / '.rueckblick' / str(self.year) / f'kanal-{self.token}'

    def picture(self, key: str, fmt: str) -> Path:
        """Path of one card picture."""
        return self.folder / f'{key}-{fmt}.png'
