from uuid import uuid4

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db.models import Exists, F, OuterRef, Sum
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html

from invoices.models import UserSystem
from .models import Completion, Order, OrderLine, Section, Warehouse
from .services import record_completion


def profile_for(request):
    return UserSystem.objects.filter(user=request.user, owner__isnull=False).first()


class OwnerAdmin(admin.ModelAdmin):
    owner_lookup = "owner_id"

    def get_queryset(self, request):
        profile = profile_for(request)
        queryset = super().get_queryset(request)
        return queryset.filter(**{self.owner_lookup: profile.owner_id}) if profile else queryset.none()

    def has_add_permission(self, request):
        return super().has_add_permission(request) and profile_for(request) is not None

    def has_delete_permission(self, request, obj=None):
        return False

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "owner":
            profile = profile_for(request)
            kwargs["queryset"] = db_field.related_model.objects.filter(pk=profile.owner_id if profile else None)
        field = super().formfield_for_foreignkey(db_field, request, **kwargs)
        if db_field.name == "owner":
            field.initial = profile.owner_id if profile else None
            field.disabled = True
        return field


@admin.register(Warehouse)
class WarehouseAdmin(OwnerAdmin):
    list_display = ("name", "code", "location")
    fields = ("owner", "name", "code", "location")

    def get_readonly_fields(self, request, obj=None):
        return ("code", "name") if obj else ()


@admin.register(Section)
class SectionAdmin(OwnerAdmin):
    owner_lookup = "warehouse__owner_id"
    list_display = ("name", "warehouse")
    fields = ("warehouse", "name")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "warehouse":
            profile = profile_for(request)
            kwargs["queryset"] = profile.owner.warehouses.all() if profile else Warehouse.objects.none()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def has_change_permission(self, request, obj=None):
        return False


class LineInline(admin.TabularInline):
    model = OrderLine
    extra = 0
    min_num = 1

    def get_formset(self, request, obj=None, **kwargs):
        return super().get_formset(request, obj, validate_min=True, **kwargs)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "item":
            kwargs["queryset"] = db_field.related_model.objects.filter(active=True)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class CompletionForm(forms.Form):
    line = forms.ModelChoiceField(queryset=OrderLine.objects.none())
    quantity = forms.DecimalField(max_digits=18, decimal_places=4, min_value=0.0001)
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    section = forms.ModelChoiceField(queryset=Section.objects.none())
    request_id = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, order, profile, day, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["line"].queryset = order.lines.select_related("item")
        self.fields["section"].queryset = Section.objects.filter(
            warehouse__owner=order.owner
        ).select_related("warehouse__owner")
        self.initial.update(
            date=day, request_id=uuid4(),
            section=profile.default_warehouse.sections.get(name=Section.DEFAULT_NAME),
        )


@admin.register(Order)
class OrderAdmin(OwnerAdmin):
    fields = ("owner", "kind", "number", "date", "supplier")
    inlines = [LineInline]
    list_display = ("number", "kind", "date", "status", "progress")
    list_filter = ("kind", "date")
    search_fields = ("number",)

    def get_queryset(self, request):
        pending = OrderLine.objects.filter(order=OuterRef("pk")).annotate(
            done=Sum("completions__quantity", default=0)
        ).filter(done__lt=F("quantity"))
        queryset = super().get_queryset(request).annotate(incomplete=Exists(pending))
        if request.method == "POST" and request.resolver_match.url_name == "stock_order_change":
            return queryset.select_for_update()
        return queryset

    @admin.display(description="Status")
    def status(self, obj):
        return "Incomplete" if obj.incomplete else "Completed"

    @admin.display(description="Daily progress")
    def progress(self, obj):
        url = reverse("admin:stock_order_progress", args=[obj.pk])
        return format_html('<a class="btn btn-sm btn-outline-primary" href="{}">Progress</a>', url)

    def has_change_permission(self, request, obj=None):
        if obj and Completion.objects.filter(line__order=obj).exists():
            return False
        return super().has_change_permission(request, obj)

    def get_urls(self):
        return [
            path("<int:order_id>/progress/", self.admin_site.admin_view(self.progress_view),
                 name="stock_order_progress"),
        ] + super().get_urls()

    def progress_view(self, request, order_id):
        order = get_object_or_404(self.get_queryset(request), pk=order_id)
        if not self.has_view_permission(request, order):
            raise PermissionDenied
        today = timezone.localdate()
        try:
            day = forms.DateField().clean(request.GET.get("date", today))
        except ValidationError:
            day = today
        day = min(day, today)
        form = None
        if request.user.has_perm("stock.add_completion"):
            form = CompletionForm(
                request.POST if request.method == "POST" else None,
                order=order, profile=profile_for(request), day=day,
            )
        if request.method == "POST":
            if form is None:
                raise PermissionDenied
            if form.is_valid():
                data = form.cleaned_data
                try:
                    record_completion(
                        user=request.user, order_id=order.pk, line_id=data["line"].pk,
                        section_id=data["section"].pk, day=data["date"],
                        quantity=data["quantity"], request_id=data["request_id"],
                    )
                except (ValidationError, ObjectDoesNotExist) as error:
                    form.add_error(None, error if isinstance(error, ValidationError) else "Reload the order.")
                else:
                    self.message_user(request, "Completion recorded in stock.", messages.SUCCESS)
                    return redirect(f"{request.path}?date={data['date'].isoformat()}")
        lines = order.progress_on(day)
        return TemplateResponse(request, "admin/stock/progress.html", {
            **self.admin_site.each_context(request),
            "title": str(order), "order": order, "lines": lines, "day": day, "today": today,
            "completed": bool(lines) and all(line.remaining == 0 for line in lines),
            "entries": Completion.objects.filter(line__order=order, date__lte=day)
                .select_related("line__item", "section__warehouse__owner", "recorded_by")
                .order_by("-date", "-pk"),
            "form": form,
        })
