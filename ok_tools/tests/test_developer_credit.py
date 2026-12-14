"""The developer credit links to denken360.de on admin and user pages."""

from django.test import TestCase
from django.urls import reverse
from registration.models import OKUser


CREDIT_URL = 'https://denken360.de'


class DeveloperCreditTests(TestCase):

    def test_user_page_shows_the_credit(self):
        response = self.client.get(reverse('privacy_policy'))

        self.assertContains(response, CREDIT_URL)

    def test_admin_shows_the_credit(self):
        staff = OKUser.objects.create_superuser(
            email='staff@example.com', password='pw')
        self.client.force_login(staff)

        response = self.client.get(reverse('admin:index'))

        self.assertContains(response, CREDIT_URL)
