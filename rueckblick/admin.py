"""Admin of the year in review: settings, the list of reviews and the two big buttons."""

from .models import KanalRueckblick
from .models import Rueckblick
from .models import RueckblickConfig
from django import forms
from django.conf import settings
from django.contrib import admin
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext
from django.utils.translation import pgettext
from ok_tools.admin_base import ModelAdmin


class RueckblickConfigForm(forms.ModelForm):
    """The settings; the mail text has to keep at least one personal link."""

    class Meta:
        """All fields, a large box for the mail."""

        model = RueckblickConfig
        fields = '__all__'
        widgets = {'mail_body': forms.Textarea(attrs={'rows': 22, 'style': 'font-family: monospace'})}

    def clean_mail_body(self):
        """Refuse a text without any of the link placeholders."""
        from .services.mail import LINKS

        text = self.cleaned_data.get('mail_body', '')
        if text.strip() and not any('{%s}' % key in text for key in LINKS):
            raise forms.ValidationError(_('The text needs at least one of the links: '
                                          '{story_url}, {wide_url}, {zip_url} or {page_url}.'))
        return text


@admin.register(RueckblickConfig)
class RueckblickConfigAdmin(ModelAdmin):
    """Year, dashboard banner, website on the cards, mail text."""

    fieldsets = (
        (None, {
            'fields': ('year', 'website', 'count_broadcasts'),
            'description': _('Cards are made for everybody with at least one broadcast in the year '
                             '(without counting broadcasts: with a new film, a rental or a room booking). '
                             'Create and send them in "Year in review" (list of reviews).'),
        }),
        (_('Dashboard banner'), {'fields': ('show_from', 'show_until')}),
        (_('Mail'), {'fields': ('mail_subject', 'mail_body')}),
    )
    form = RueckblickConfigForm

    def get_object(self, request, object_id, from_field=None):
        """Show the standard subject and text to edit while none of their own is stored."""
        from .services.mail import standard_body
        from .services.mail import standard_subject

        obj = super().get_object(request, object_id, from_field)
        if obj is not None and request.method == 'GET':
            obj.mail_subject = obj.mail_subject or standard_subject()
            obj.mail_body = obj.mail_body or standard_body()
        return obj


def _mail_ready() -> bool:
    return bool(getattr(settings, 'SITE_BASE_URL', ''))


@admin.register(Rueckblick)
class RueckblickAdmin(ModelAdmin):
    """Who has a review, whether it was mailed and opened."""

    list_display = ['name', 'year', 'card_count', 'airings', 'rendered_at', 'mailed_at', 'opened_at',
                    'page_link']
    list_filter = ['year', ('mailed_at', admin.EmptyFieldListFilter),
                   ('opened_at', admin.EmptyFieldListFilter)]
    search_fields = ['name', 'user__email']
    readonly_fields = ['user', 'year', 'name', 'stats', 'card_list', 'rendered_at', 'mailed_at',
                       'opened_at', 'page_link']
    exclude = ['cards']
    actions = ['rebuild_action', 'mail_action', 'test_mail_action']
    change_list_template = 'admin/rueckblick/rueckblick/change_list.html'

    def has_add_permission(self, request):
        """Reviews are only made by the buttons, never by hand."""
        return False

    @admin.display(description=_('Cards'))
    def card_count(self, obj):
        """How many cards the review has."""
        return len(obj.cards or [])

    @admin.display(description=_('Broadcasts'))
    def airings(self, obj):
        """Broadcasts of the year."""
        return (obj.stats or {}).get('airings', 0)

    @admin.display(description=_('New films'))
    def new_films(self, obj):
        """New films of the year (by release date when broadcasts are not counted)."""
        return (obj.stats or {}).get('premieres', 0)

    def get_list_display(self, request):
        """Without counting broadcasts the column shows the new films."""
        columns = list(super().get_list_display(request))
        if not RueckblickConfig.get_config().count_broadcasts:
            columns = ['new_films' if c == 'airings' else c for c in columns]
        return columns

    @admin.display(description=_('Cards'))
    def card_list(self, obj):
        """List what every card says, one per line."""
        return format_html('<br>'.join('{}' for _card in obj.cards or []),
                           *[card.get('text', card['key']) for card in obj.cards or []])

    @admin.display(description=_('Page'))
    def page_link(self, obj):
        """Link to the personal page."""
        if not obj.rendered_at:
            return '-'
        return format_html('<a href="{}" target="_blank" rel="noopener">{}</a>',
                           reverse('rueckblick:show', args=[obj.token]),
                           pgettext('year in review', 'Open'))

    # --- actions on selected reviews ------------------------------------------------

    @admin.action(description=_('Count and render the selected reviews again'),
                  permissions=['change'])
    def rebuild_action(self, request, queryset):
        """Count and render the selected reviews again."""
        from .services.build import build

        done = 0
        for review in queryset.select_related('user', 'user__profile'):
            if build(review.user, review.year):
                done += 1
        self.message_user(request, ngettext('%(n)s review rendered.', '%(n)s reviews rendered.', done)
                          % {'n': done}, messages.SUCCESS)

    @admin.action(description=_('Send the mail to the selected users'), permissions=['change'])
    def mail_action(self, request, queryset):
        """Send the mail to the selected users, also a second time."""
        from .services.mail import send

        if not _mail_ready():
            self.message_user(request, _('SITE_BASE_URL is not set, the mail would have no link.'),
                              messages.ERROR)
            return
        sent, failed = 0, 0
        for review in queryset.filter(rendered_at__isnull=False).exclude(user__email='').select_related('user'):
            try:
                send(review)
                sent += 1
            except Exception:
                failed += 1
        self.message_user(request, ngettext('%(n)s mail sent.', '%(n)s mails sent.', sent) % {'n': sent},
                          messages.SUCCESS if not failed else messages.WARNING)
        if failed:
            self.message_user(request, ngettext('%(n)s mail failed, see the log.',
                                                '%(n)s mails failed, see the log.', failed) % {'n': failed},
                              messages.ERROR)

    @admin.action(description=_('Send a test mail of the first selected review to me'),
                  permissions=['change'])
    def test_mail_action(self, request, queryset):
        """Send the first selected review to the staff member's own address."""
        from .services.mail import send

        review = queryset.filter(rendered_at__isnull=False).select_related('user').first()
        if review is None or not request.user.email or not _mail_ready():
            self.message_user(request, _('No rendered review selected, no mail address of yours '
                                         'or SITE_BASE_URL not set.'), messages.ERROR)
            return
        send(review, to_email=request.user.email)
        self.message_user(request, _('Test mail sent to %(mail)s.') % {'mail': request.user.email},
                          messages.SUCCESS)

    # --- the two buttons above the list ----------------------------------------------

    def get_urls(self):
        """Add the two buttons above the list."""
        info = self.model._meta.app_label, self.model._meta.model_name
        return [
            path('build-all/', self.admin_site.admin_view(self.build_all_view), name='%s_%s_build_all' % info),
            path('send-all/', self.admin_site.admin_view(self.send_all_view), name='%s_%s_send_all' % info),
            path('build-one/', self.admin_site.admin_view(self.build_one_view), name='%s_%s_build_one' % info),
        ] + super().get_urls()

    def changelist_view(self, request, extra_context=None):
        """Show the numbers of the configured year above the list."""
        config = RueckblickConfig.get_config()
        reviews = Rueckblick.objects.filter(year=config.year)
        extra_context = {
            **(extra_context or {}),
            'review_year': config.year,
            'count_broadcasts': config.count_broadcasts,
            'review_count': reviews.filter(rendered_at__isnull=False).count(),
            'review_unmailed': reviews.filter(rendered_at__isnull=False, mailed_at__isnull=True)
                                      .exclude(user__email='').count(),
            'review_opened': reviews.filter(opened_at__isnull=False).count(),
        }
        return super().changelist_view(request, extra_context)

    def _check(self, request):
        if request.method != 'POST' or not self.has_change_permission(request):
            raise PermissionDenied()

    def build_all_view(self, request):
        """Start rendering every review of the configured year in the background."""
        from .tasks import build_all_task

        self._check(request)
        year = RueckblickConfig.get_config().year
        build_all_task.delay(year)
        self.message_user(request, _('The cards for %(year)s are being made in the background; '
                                     'reload this list in a few minutes.') % {'year': year},
                          messages.SUCCESS)
        return redirect('admin:rueckblick_rueckblick_changelist')

    def send_all_view(self, request):
        """Mail every rendered, not yet mailed review of the configured year."""
        from .tasks import send_all_task

        self._check(request)
        if not _mail_ready():
            self.message_user(request, _('SITE_BASE_URL is not set, the mail would have no link.'),
                              messages.ERROR)
            return redirect('admin:rueckblick_rueckblick_changelist')
        year = RueckblickConfig.get_config().year
        send_all_task.delay(year)
        self.message_user(request, _('The mails for %(year)s are being sent in the background.')
                          % {'year': year}, messages.SUCCESS)
        return redirect('admin:rueckblick_rueckblick_changelist')

    def build_one_view(self, request):
        """Make (or make again) the cards of one person, optionally mail them at once."""
        from .selectors import recipients
        from .services.build import build
        from .services.build import names

        if not self.has_change_permission(request):
            raise PermissionDenied()
        config = RueckblickConfig.get_config()
        year = config.year
        people = list(recipients(year, broadcasts=config.count_broadcasts))
        if request.method == 'POST':
            user = next((u for u in people if str(u.pk) == request.POST.get('user')), None)
            if user is None:
                text = (_('Choose a person with a broadcast in %(year)s.') if config.count_broadcasts
                        else _('Choose a person from the list.'))
                self.message_user(request, text % {'year': year}, messages.ERROR)
                return redirect('admin:rueckblick_rueckblick_build_one')
            review = build(user, year, config)
            if review is None:
                text = (_('No broadcast in %(year)s, no cards made.') if config.count_broadcasts
                        else _('Nothing to show in %(year)s, no cards made.'))
                self.message_user(request, text % {'year': year}, messages.WARNING)
                return redirect('admin:rueckblick_rueckblick_build_one')
            self.message_user(request, _('Cards for %(name)s made.') % {'name': review.name}, messages.SUCCESS)
            if request.POST.get('send') and user.email:
                from .services.mail import send

                if not _mail_ready():
                    self.message_user(request, _('SITE_BASE_URL is not set, the mail would have no link.'),
                                      messages.ERROR)
                else:
                    send(review)
                    self.message_user(request, _('Mail sent to %(mail)s.') % {'mail': user.email},
                                      messages.SUCCESS)
            return redirect('admin:rueckblick_rueckblick_change', review.pk)

        made = set(Rueckblick.objects.filter(year=year, rendered_at__isnull=False)
                   .values_list('user_id', flat=True))
        choices = sorted(((u.pk, names(u)[0] or u.email, u.email, u.pk in made) for u in people),
                         key=lambda c: c[1].lower())
        context = {
            **self.admin_site.each_context(request),
            'opts': self.model._meta,
            'title': _('Make the cards of one person'),
            'year': year,
            'count_broadcasts': config.count_broadcasts,
            'choices': choices,
        }
        return TemplateResponse(request, 'admin/rueckblick/rueckblick/build_one.html', context)



@admin.register(KanalRueckblick)
class KanalRueckblickAdmin(ModelAdmin):
    """The channel's own year: make the cards, look at them, make the page public."""

    list_display = ['year', 'card_count', 'rendered_at', 'public', 'page_link', 'public_link']
    list_editable = ['public']
    fields = ['year', 'public', 'page_link', 'public_link', 'previews', 'card_list', 'rendered_at', 'stats']
    readonly_fields = ['year', 'page_link', 'public_link', 'previews', 'card_list', 'rendered_at', 'stats']
    change_list_template = 'admin/rueckblick/kanalrueckblick/change_list.html'

    def has_add_permission(self, request):
        """Made by the button, never by hand."""
        return False

    @admin.display(description=_('Cards'))
    def card_count(self, obj):
        """How many cards there are."""
        return len(obj.cards or [])

    @admin.display(description=_('Cards'))
    def card_list(self, obj):
        """What every card says, one per line."""
        return format_html('<br>'.join('{}' for _card in obj.cards or []),
                           *[card.get('text', card['key']) for card in obj.cards or []])

    @admin.display(description=_('Pictures'))
    def previews(self, obj):
        """The 16:9 cards, small."""
        from .views import _picture_url

        if not obj.rendered_at:
            return '-'
        from django.utils.html import format_html_join

        links = format_html_join(
            '', '<a href="{0}" target="_blank" rel="noopener"><img src="{0}" alt="" '
                'style="width:240px;border-radius:6px"></a>',
            ((_picture_url(obj, card['key'], 'wide'),) for card in obj.cards))
        return format_html('<div style="display:flex;flex-wrap:wrap;gap:8px">{}</div>', links)

    @admin.display(description=_('Page'))
    def page_link(self, obj):
        """The page for staff (and, once public, for everybody with the link)."""
        if not obj.rendered_at:
            return '-'
        return format_html('<a href="{}" target="_blank" rel="noopener">{}</a>',
                           reverse('rueckblick:show', args=[obj.token]),
                           pgettext('year in review', 'Open'))

    @admin.display(description=_('Public address'))
    def public_link(self, obj):
        """The plain address for the website, once public."""
        if not obj.public or not obj.rendered_at:
            return '-'
        url = reverse('rueckblick:channel', args=[obj.year])
        return format_html('<a href="{0}" target="_blank" rel="noopener">{0}</a>', url)

    def get_urls(self):
        """Add the button above the list."""
        info = self.model._meta.app_label, self.model._meta.model_name
        return [
            path('build/', self.admin_site.admin_view(self.build_view), name='%s_%s_build' % info),
        ] + super().get_urls()

    def changelist_view(self, request, extra_context=None):
        """Name the configured year on the button."""
        extra_context = {**(extra_context or {}), 'review_year': RueckblickConfig.get_config().year}
        return super().changelist_view(request, extra_context)

    def build_view(self, request):
        """Count and render the channel's year of the settings in the background."""
        from .tasks import build_channel_task

        if request.method != 'POST' or not self.has_change_permission(request):
            raise PermissionDenied()
        year = RueckblickConfig.get_config().year
        build_channel_task.delay(year)
        self.message_user(request, _('The channel cards for %(year)s are being made in the background; '
                                     'reload this list in a minute.') % {'year': year}, messages.SUCCESS)
        return redirect('admin:rueckblick_kanalrueckblick_changelist')
