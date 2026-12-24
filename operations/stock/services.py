from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError as PostingError

from invoices.models import UserSystem
from operations.services import audit, move_stock, total
from .models import Completion, Order, OrderLine, Section


@transaction.atomic
def record_completion(*, user, order_id, line_id, section_id, day, quantity, request_id):
    if not user.has_perms(("stock.view_order", "stock.add_completion")):
        raise PermissionDenied
    profile = UserSystem.objects.select_for_update().get(user=user)
    order = Order.objects.select_for_update().get(pk=order_id, owner_id=profile.owner_id)
    line = OrderLine.objects.select_for_update().get(pk=line_id, order=order)
    section = Section.objects.get(pk=section_id, warehouse__owner_id=order.owner_id)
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
    remaining = line.quantity - total(line.completions.all(), "quantity")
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
