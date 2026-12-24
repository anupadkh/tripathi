from django.contrib import admin
from django.apps import apps
from invoices.ownership import for_owner
from .ownership import scoped_audit_events


class OperationsReadOnlyAdmin(admin.ModelAdmin):
    """Posting must go through the validated service/API, never generic admin edits."""

    def get_model_perms(self, request):
        return {}

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if self.model.__name__ == "AuditEvent":
            return scoped_audit_events(queryset, request)
        field = {
            "CustomerReceipt": "owner_id",
            "PaymentAllocation": "receipt__owner_id",
            "DensityGroup": "invoice__owner_id",
            "SalesLineStock": "line__invoice__owner_id",
        }.get(self.model.__name__)
        return for_owner(queryset, request, field) if field else queryset

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


for model in apps.get_app_config("operations").get_models():
    if model.__name__ not in ("AccessToken", "IdempotencyRecord"):
        admin.site.register(model, OperationsReadOnlyAdmin)
