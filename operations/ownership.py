from django.db.models import Q

from invoices.models import Invoice, OpeningBalance, Payment
from invoices.ownership import for_owner
from . import models


def scoped_audit_events(queryset, request):
    """Audit payloads include billing details, even when the original row is hidden."""
    visible = Q()
    billing_models = (Invoice, Payment, OpeningBalance, models.CustomerReceipt)
    for model in billing_models:
        ids = for_owner(model.objects.all(), request).values("pk")
        visible |= Q(resource=model._meta.label_lower, resource_id__in=ids)
    return queryset.filter(visible | ~Q(resource__in=[model._meta.label_lower for model in billing_models]))
