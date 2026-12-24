from hashlib import sha256
from uuid import uuid5

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError as PostingError

from invoices.models import UserSystem
from operations.models import IdempotencyRecord, StockMovement
from operations.services import audit, move_stock, total
from .models import Completion, InventoryReversal, ItemType, Order, OrderLine, Section, WarehouseBalance


def inventory_entries(item_type):
    return StockMovement.objects.filter(
        item_id=item_type.item_id,
        location__section__warehouse__owner_id=item_type.owner_id,
        kind__in=("manual_entry", "stock_job", "stock_purchase"),
        quantity__gt=0,
    )


@transaction.atomic
def unpost_inventory(*, user, item_type_id, entry_id, reason, pin):
    if not user.has_perm("stock.change_itemtype"):
        raise PermissionDenied
    reason = reason.strip()
    if not reason or len(reason) > 500:
        raise ValidationError("Enter a reason of up to 500 characters.")
    profile = UserSystem.objects.select_for_update().get(user=user, owner__isnull=False)
    item_type = ItemType.objects.get(pk=item_type_id, owner_id=profile.owner_id)
    if error := item_type.owner.unpost_pin_error(pin):
        raise ValidationError(error)
    entry = inventory_entries(item_type).select_for_update(of=("self",)).get(pk=entry_id)
    if InventoryReversal.objects.filter(entry=entry).exists():
        raise ValidationError("This entry has already been unposted.")
    completion = None
    if entry.kind != "manual_entry":
        if not user.has_perms(("stock.view_order", "stock.add_completion")):
            raise PermissionDenied
        value = entry.reference.removeprefix("stock:completion:")
        if not value.isdecimal():
            raise ValidationError("The original order completion could not be verified.")
        completion = Completion.objects.get(
            pk=int(value), line__order__owner_id=profile.owner_id,
            line__item_id=entry.item_id, section__ledger_location_id=entry.location_id,
            quantity=entry.quantity, date=entry.date,
        )
        Order.objects.select_for_update().get(pk=completion.line.order_id)
    day = timezone.localdate()
    try:
        move_stock(entry.item, entry.location, -entry.quantity, day, "inventory_unpost", f"stock:unpost:{entry.pk}")
    except PostingError as error:
        raise ValidationError(error.detail) from error
    InventoryReversal.objects.create(
        entry=entry, completion=completion, date=day, reason=reason, recorded_by=user,
    )
    audit(user, item_type, "inventory_unpost", {
        "entry": entry.pk, "reason": reason, "quantity": str(entry.quantity),
        "location": entry.location_id, "completion": completion.pk if completion else None,
    })


@transaction.atomic
def add_inventory(*, user, item_type_id, day, quantity, entry_type, job_id, request_id):
    if not user.has_perm("stock.change_itemtype"):
        raise PermissionDenied
    profile = UserSystem.objects.select_for_update().get(user=user, owner__isnull=False)
    item_type = ItemType.objects.select_related("item").get(
        pk=item_type_id, owner_id=profile.owner_id, item__active=True
    )
    if day > timezone.localdate() or quantity <= 0:
        raise ValidationError("Use a positive quantity and a date no later than today.")
    key = f"stock:entry:{request_id}"
    fingerprint = sha256(repr((profile.owner_id, item_type_id, day, quantity, entry_type, job_id)).encode()).hexdigest()
    previous = IdempotencyRecord.objects.filter(user=user, key=key).first()
    if previous:
        if previous.request_hash != fingerprint:
            raise ValidationError("This entry was already used. Reload the form.")
        return
    section = profile.default_warehouse.default_section
    if section.warehouse.owner_id != profile.owner_id:
        raise PermissionDenied
    if entry_type == "manual" and not job_id:
        try:
            move_stock(item_type.item, section.ledger_location, quantity, day, "manual_entry", key)
        except PostingError as error:
            raise ValidationError(error.detail) from error
    elif entry_type == "fromJobOrder" and job_id:
        if not user.has_perms(("stock.view_order", "stock.add_completion")):
            raise PermissionDenied
        job = Order.objects.select_for_update().get(
            pk=job_id, owner_id=profile.owner_id, kind=Order.Kind.JOB
        )
        lines = job.lines.select_for_update().filter(item_id=item_type.item_id).order_by("pk")
        remaining = quantity
        for line in lines:
            amount = min(remaining, line.remaining_quantity())
            if amount > 0:
                _post_completion(user, line, section, day, amount, uuid5(request_id, str(line.pk)))
                remaining -= amount
            if not remaining:
                break
        if remaining:
            raise ValidationError(f"Only {quantity - remaining} remain for this item on the job.")
    else:
        raise ValidationError("Select a JobID only for From Job Order entries.")
    audit(user, item_type, "inventory_entry", {
        "type": entry_type, "date": day.isoformat(), "quantity": str(quantity),
        "job_id": job_id, "section": section.pk, "reference": key,
    })
    IdempotencyRecord.objects.create(user=user, key=key, request_hash=fingerprint, response={"item": item_type.pk})


@transaction.atomic
def transfer_stock(*, user, balance_id, destination_id, quantity, request_id):
    if not user.has_perms(("stock.view_warehousebalance", "stock.change_warehousebalance")):
        raise PermissionDenied
    profile = UserSystem.objects.select_for_update().get(user=user, owner__isnull=False)
    source = WarehouseBalance.objects.get(pk=balance_id, location__section__warehouse__owner=profile.owner)
    destination = Section.objects.get(pk=destination_id, warehouse__owner=profile.owner)
    if source.location_id == destination.ledger_location_id or quantity <= 0:
        raise ValidationError("Choose a different section and a positive quantity.")
    reference = f"stock:transfer:{request_id}"
    previous = StockMovement.objects.filter(reference=reference)
    if previous.exists():
        if previous.filter(item=source.item, location=source.location, quantity=-quantity).exists() and (
            previous.filter(item=source.item, location=destination.ledger_location, quantity=quantity).exists()
        ):
            return
        raise ValidationError("This transfer was already submitted. Reload the form.")
    day = timezone.localdate()
    try:
        move_stock(source.item, source.location, -quantity, day, "transfer_out", reference)
        move_stock(source.item, destination.ledger_location, quantity, day, "transfer_in", reference)
    except PostingError as error:
        raise ValidationError(error.detail) from error
    audit(user, source, "transfer", {
        "destination": destination.pk, "quantity": str(quantity), "reference": reference,
    })


@transaction.atomic
def record_completion(*, user, order_id, line_id, section_id, day, quantity, request_id):
    if not user.has_perms(("stock.view_order", "stock.add_completion")):
        raise PermissionDenied
    profile = UserSystem.objects.select_for_update().get(user=user)
    order = Order.objects.select_for_update().get(pk=order_id, owner_id=profile.owner_id)
    line = OrderLine.objects.select_for_update().get(pk=line_id, order=order)
    section = Section.objects.get(pk=section_id, warehouse__owner_id=order.owner_id)
    return _post_completion(user, line, section, day, quantity, request_id)


@transaction.atomic
def complete_job(*, user, order_id, section_id, day, request_id):
    if not user.has_perms(("stock.view_order", "stock.add_completion")):
        raise PermissionDenied
    profile = UserSystem.objects.select_for_update().get(user=user, owner__isnull=False)
    order = Order.objects.select_for_update().get(
        pk=order_id, owner=profile.owner, kind=Order.Kind.JOB
    )
    section = Section.objects.get(pk=section_id, warehouse__owner=profile.owner)
    lines = order.lines.select_for_update().order_by("item_id", "pk")
    if not lines:
        raise ValidationError("Add at least one item before completing this job.")
    count = 0
    for line in lines:
        remaining = line.remaining_quantity()
        if remaining > 0:
            _post_completion(user, line, section, day, remaining, uuid5(request_id, str(line.pk)))
            count += 1
    return count


def _post_completion(user, line, section, day, quantity, request_id):
    order = line.order
    existing = Completion.objects.filter(request_id=request_id).first()
    if existing:
        if (existing.line_id, existing.section_id, existing.date, existing.quantity, existing.recorded_by_id) != (
            line.pk, section.pk, day, quantity, user.pk
        ):
            raise ValidationError("This submission was already used. Reload the form.")
        return existing
    if not order.date <= day <= timezone.localdate():
        raise ValidationError("Use a date from the order date through today.")
    completion = Completion(
        line=line, section=section, date=day, quantity=quantity,
        recorded_by=user, request_id=request_id,
    )
    completion.full_clean()
    remaining = line.remaining_quantity()
    if quantity > remaining:
        raise ValidationError(f"Only {remaining} {line.item.unit} remain on this line.")
    completion.save()
    try:
        move_stock(
            line.item, section.ledger_location, quantity, day,
            f"stock_{order.kind}", f"stock:completion:{completion.pk}",
        )
    except PostingError as error:
        raise ValidationError(error.detail) from error
    audit(user, completion, "complete", {"order": order.pk, "section": section.pk})
    return completion
