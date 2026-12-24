from django.core.exceptions import PermissionDenied

from .models import UserSystem


def owner_id_for(request):
    if not hasattr(request, "_billing_owner_id"):
        request._billing_owner_id = None
        if request.user.is_authenticated:
            request._billing_owner_id = UserSystem.objects.filter(
                user_id=request.user.pk
            ).values_list("owner_id", flat=True).first()
    return request._billing_owner_id


def require_owner(request):
    owner_id = owner_id_for(request)
    if owner_id is None:
        raise PermissionDenied("Assign a company to this user before entering transactions.")
    return owner_id


def for_owner(queryset, request, field="owner_id"):
    owner_id = owner_id_for(request)
    return queryset.filter(**{field: owner_id}) if owner_id is not None else queryset.none()
