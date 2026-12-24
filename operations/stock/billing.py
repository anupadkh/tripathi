from collections import defaultdict
from decimal import Decimal
from hashlib import sha256

from django.db.models import F, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from operations.models import StockBalance, StockItem, StockMovement, Location
from operations.services import move_stock
from .models import InvoiceAllocation


class ShortageWarning(Exception):
    def __init__(self, messages, token):
        self.messages = messages
        self.token = token


def outstanding(invoice):
    if not invoice.pk:
        return {}
    movements = StockMovement.objects.filter(
        reference__startswith=f"legacy-invoice:{invoice.pk}:"
    ).values("item_id", "location_id").annotate(net=Sum("quantity"))
    return {(row["item_id"], row["location_id"]): -row["net"] for row in movements if row["net"]}


def returnable_stock(invoice):
    """Match outstanding deductions to coded lines in their original sections."""
    deducted = outstanding(invoice)
    if not deducted or not invoice.owner_id:
        return {}
    allocations = InvoiceAllocation.objects.filter(
        line__invoice=invoice,
        line__warehouse_code=F("item_type__code"),
        item_type__owner_id=invoice.owner_id,
        section__warehouse__owner_id=invoice.owner_id,
    ).exclude(line__warehouse_code="").values(
        "item_type__item_id", "section__ledger_location_id"
    ).annotate(quantity=Sum("quantity"))
    eligible = {}
    for allocation in allocations:
        key = (allocation["item_type__item_id"], allocation["section__ledger_location_id"])
        if deducted.get(key, 0) > 0:
            eligible[key] = min(deducted[key], allocation["quantity"])
    return eligible


def shortage_policy(owner, user):
    policies = set(owner.stock_policies.filter(role__in=user.groups.all()).values_list("policy", flat=True))
    return next((policy for policy in ("stop", "warn", "ignore") if policy in policies), "stop")


def reconcile(invoice, user, allocations, *, confirmation="", returning=False, submission=None):
    """Caller holds the invoice lock and the posting transaction."""
    previous = returnable_stock(invoice) if returning else outstanding(invoice)
    wanted = defaultdict(Decimal)
    for item_type, section, quantity in allocations:
        wanted[item_type.item_id, section.ledger_location_id] += quantity
    keys = sorted(set(previous) | set(wanted))
    if not keys:
        return {}
    item_ids = {key[0] for key in keys}
    items = {item.pk: item for item in StockItem.objects.select_for_update().filter(pk__in=item_ids).order_by("pk")}
    locations = Location.objects.in_bulk(key[1] for key in keys)
    policy = shortage_policy(invoice.owner, user)
    changes = []
    shortages = []
    for key in keys:
        item_id, location_id = key
        delta = previous.get(key, 0) - wanted[key]
        if not delta:
            continue
        changes.append((items[item_id], locations[location_id], delta))
        if delta < 0:
            balance = StockBalance.objects.filter(item_id=item_id, location_id=location_id).first()
            available = balance.quantity if balance else Decimal(0)
            if available < -delta:
                shortages.append(
                    f"{items[item_id].sku} at {locations[location_id].name}: "
                    f"available {available}, requested {-delta}."
                )
    if shortages and policy == "stop":
        raise ValidationError(shortages)
    if shortages and policy == "warn":
        token = sha256(repr((user.pk, invoice.owner_id, submission or invoice.pk, invoice.revision, shortages)).encode()).hexdigest()
        if token != confirmation:
            raise ShortageWarning(shortages, token)
    reference = f"legacy-invoice:{invoice.pk}:{invoice.revision}"
    for item, location, delta in changes:
        move_stock(
            item, location, delta, timezone.localdate() if returning else invoice.date,
            "legacy_sale" if delta < 0 else "legacy_return", reference,
            allow_shortage=policy != "stop",
        )
    return {"stock_reference": reference, "policy": policy, "shortages": shortages}
