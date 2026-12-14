"""Read queries of the rental app."""
from .models import RentalIssue
from .models import RentalItem
from .models import RentalTransaction
from django.db.models import Prefetch
from django.db.models import Q
from inventory.models import InventoryItem


HISTORY_MATCH_LIMIT = 50


def find_items_for_history(query):
    """Return the inventory items an item-history search means.

    An exact inventory number (case ignored) or an exact serial number
    wins, so a full number never lists ``OK-112`` beside ``OK-12``.
    Otherwise every item whose number, owner number or device serial
    number contains the text is returned, at most ``HISTORY_MATCH_LIMIT``.
    """
    query = (query or '').strip()
    if not query:
        return []
    items = InventoryItem.objects.select_related('manufacturer')
    exact = list(items.filter(
        Q(inventory_number__iexact=query)
        | Q(units__serial_number__iexact=query)
    ).distinct().order_by('inventory_number'))
    if exact:
        return exact
    return list(items.filter(
        Q(inventory_number__icontains=query)
        | Q(inventory_number_owner__icontains=query)
        | Q(units__serial_number__icontains=query)
    ).distinct().order_by('inventory_number')[:HISTORY_MATCH_LIMIT])


def item_rental_history(item):
    """Return every rental line of an inventory item, newest rental first.

    Each line carries its issues and returns (``transactions``) and the
    problems reported for it (``issues``), oldest first, so the page reads
    as a timeline within one rental.
    """
    return list(
        RentalItem.objects.filter(inventory_item=item)
        .select_related(
            'rental_request',
            'rental_request__user',
            'rental_request__user__profile',
        )
        .prefetch_related(
            Prefetch(
                'transactions',
                queryset=RentalTransaction.objects.select_related(
                    'performed_by', 'performed_by__profile',
                ).order_by('performed_at', 'pk'),
            ),
            Prefetch(
                'issues',
                queryset=RentalIssue.objects.select_related(
                    'reported_by', 'reported_by__profile',
                ).order_by('reported_at', 'pk'),
            ),
        )
        .order_by('-rental_request__requested_start_date', '-pk')
    )
