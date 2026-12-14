"""Tests for the item history page and the inventory-number search."""

from datetime import timedelta
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from inventory.models import Category
from inventory.models import InventoryItem
from inventory.models import InventoryUnit
from inventory.models import Location
from registration.models import OKUser
from rental.models import RentalIssue
from rental.models import RentalItem
from rental.models import RentalRequest
from rental.models import RentalTransaction
from rental.selectors import find_items_for_history


class ItemHistoryTests(TestCase):
    """The history page lists every rental of one item with its events."""

    def setUp(self):
        self.staff = OKUser.objects.create_user(
            email='staff@example.com', password='pw', is_staff=True)
        self.borrower = OKUser.objects.create_user(
            email='max.mustermann@example.com', password='pw')
        location = Location.objects.create(name='Schrank 1')
        category = Category.objects.create(name='Kameras')
        self.camera = InventoryItem.objects.create(
            inventory_number='OK-12', description='Kamera (Demo)',
            quantity=1, status='in_stock', location=location,
            category=category)
        self.other = InventoryItem.objects.create(
            inventory_number='OK-112', description='Stativ (Demo)',
            quantity=1, status='in_stock', location=location,
            category=category)
        InventoryUnit.objects.create(item=self.camera, serial_number='SN-4711')
        self.client.force_login(self.staff)

    def _rental(self, item, project, *, status='returned', days_ago=10):
        start = timezone.now() - timedelta(days=days_ago)
        rental = RentalRequest.objects.create(
            user=self.borrower, created_by=self.staff, project_name=project,
            purpose='x', requested_start_date=start,
            requested_end_date=start + timedelta(days=2), status=status)
        line = RentalItem.objects.create(
            rental_request=rental, inventory_item=item, quantity_requested=1,
            quantity_issued=1,
            quantity_returned=1 if status == 'returned' else 0)
        return rental, line

    def _get(self, **params):
        return self.client.get(reverse('rental:item_history'), params)

    def test_exact_number_does_not_list_longer_numbers(self):
        self.assertEqual(find_items_for_history('ok-12'), [self.camera])

    def test_serial_number_finds_its_item(self):
        self.assertEqual(find_items_for_history('SN-4711'), [self.camera])

    def test_partial_number_lists_every_match(self):
        self.assertCountEqual(
            find_items_for_history('OK-1'), [self.camera, self.other])

    def test_history_shows_rentals_events_and_problems(self):
        old, old_line = self._rental(self.camera, 'Dreh Stadtfest')
        RentalTransaction.objects.create(
            rental_item=old_line, transaction_type='issue', quantity=1,
            performed_by=self.staff)
        RentalTransaction.objects.create(
            rental_item=old_line, transaction_type='return', quantity=1,
            performed_by=self.staff, condition='fair')
        RentalIssue.objects.create(
            rental_item=old_line, issue_type='damaged', severity='minor',
            description='Kratzer am Display', reported_by=self.staff)
        self._rental(self.camera, 'Interview Rathaus', status='issued',
                     days_ago=1)
        self._rental(self.other, 'Fremde Ausleihe')

        response = self._get(q='OK-12')

        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn('Dreh Stadtfest', content)
        self.assertIn('Interview Rathaus', content)
        self.assertNotIn('Fremde Ausleihe', content)
        self.assertIn('Kratzer am Display', content)
        self.assertIn('SN-4711', content)
        self.assertEqual(response.context['rental_count'], 2)
        self.assertEqual(response.context['out_now'], 1)
        self.assertEqual(response.context['issue_count'], 1)
        rows = response.context['rows']
        # Newest rental first, its events oldest first.
        self.assertEqual(rows[0]['rental'].project_name, 'Interview Rathaus')
        self.assertEqual(
            [t['tx'].transaction_type for t in rows[1]['transactions']],
            ['issue', 'return'])

    def test_several_matches_offer_a_choice(self):
        response = self._get(q='OK-1')

        self.assertIsNone(response.context['item'])
        self.assertCountEqual(
            response.context['matches'], [self.camera, self.other])
        self.assertContains(response, f'?item={self.other.pk}')

    def test_choice_link_opens_that_item(self):
        self._rental(self.other, 'Stativ-Ausleihe')

        response = self._get(item=self.other.pk)

        self.assertEqual(response.context['item'], self.other)
        self.assertContains(response, 'Stativ-Ausleihe')

    def test_unknown_number_says_so(self):
        response = self._get(q='XYZ-999')

        self.assertIsNone(response.context['item'])
        self.assertEqual(response.context['matches'], [])

    def test_page_is_staff_only(self):
        self.client.force_login(self.borrower)

        response = self._get(q='OK-12')

        self.assertNotEqual(response.status_code, 200)

    def test_rental_list_search_finds_inventory_number_once(self):
        rental, _line = self._rental(self.camera, 'Dreh Stadtfest')
        RentalItem.objects.create(
            rental_request=rental, inventory_item=self.other,
            quantity_requested=1)
        self._rental(self.other, 'Nur Stativ')

        response = self.client.get(reverse('rental:list'), {'q': 'OK-12'})

        projects = [row['project'] for row in response.context['rentals']]
        self.assertEqual(projects, ['Dreh Stadtfest'])
