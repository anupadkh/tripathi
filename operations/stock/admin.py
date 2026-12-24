from uuid import uuid4

from django import forms
from django.contrib import admin, messages
from django.core.paginator import Paginator
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import models
from django.db.models import Exists, F, OuterRef, Q, Sum
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html

from invoices.forms import UnpostPinField
from invoices.models import UserSystem
from .models import Completion, ItemRate, ItemType, Order, OrderLine, Section, StockPolicy, Warehouse, WarehouseBalance
from .services import add_inventory, complete_job, inventory_entries, record_completion, transfer_stock, unpost_inventory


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


@admin.register(StockPolicy)
class StockPolicyAdmin(OwnerAdmin):
    list_display = ("owner", "role", "policy")
    list_filter = ("policy",)
    search_fields = ("owner__name", "role__name")
    list_select_related = ("owner", "role")
    ordering = ("owner__name", "role__name")

    def get_queryset(self, request):
        if request.user.is_superuser:
            return admin.ModelAdmin.get_queryset(self, request)
        return super().get_queryset(request)

    def has_add_permission(self, request):
        return request.user.is_superuser or super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return admin.ModelAdmin.has_delete_permission(self, request, obj)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if request.user.is_superuser:
            return admin.ModelAdmin.formfield_for_foreignkey(self, db_field, request, **kwargs)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class WarehouseForm(forms.ModelForm):
    def clean_code(self):
        code = self.cleaned_data["code"]
        if self.instance.pk and self.instance.owner.warehouses.filter(code=code).exclude(pk=self.instance.pk).exists():
            raise ValidationError("This warehouse code is already in use by your company.")
        return code


@admin.register(Warehouse)
class WarehouseAdmin(OwnerAdmin):
    form = WarehouseForm
    list_display = ("name", "code", "location", "owner")
    fields = ("owner", "name", "code", "location")

    def get_readonly_fields(self, request, obj=None):
        if not obj:
            return ()
        if obj.code == Warehouse.DEFAULT_CODE:
            return ("owner", "code")
        return ("owner",)


class SectionForm(forms.ModelForm):
    def clean_name(self):
        name = self.cleaned_data["name"]
        if self.instance.pk and "warehouse" not in self.fields:
            if self.instance.warehouse.sections.filter(name=name).exclude(pk=self.instance.pk).exists():
                raise ValidationError("This section name is already in use in this warehouse.")
        return name


@admin.register(Section)
class SectionAdmin(OwnerAdmin):
    form = SectionForm
    owner_lookup = "warehouse__owner_id"
    list_display = ("name", "warehouse", "is_default")
    fields = ("warehouse", "name")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "warehouse":
            profile = profile_for(request)
            kwargs["queryset"] = profile.owner.warehouses.all() if profile else Warehouse.objects.none()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_readonly_fields(self, request, obj=None):
        if obj and (obj.is_default or obj.ledger_location.stockmovement_set.exists()):
            return ("warehouse",)
        return ()


class RateInline(admin.TabularInline):
    model = ItemRate
    extra = 1
    ordering = ("-effective_from_date",)


class TransferForm(forms.Form):
    destination = forms.ModelChoiceField(queryset=Section.objects.none())
    quantity = forms.DecimalField(max_digits=18, decimal_places=4, min_value=0.0001)
    request_id = forms.UUIDField(widget=forms.HiddenInput, initial=uuid4)


@admin.register(WarehouseBalance)
class WarehouseBalanceAdmin(OwnerAdmin):
    owner_lookup = "location__section__warehouse__owner_id"
    list_display = ("item", "section", "quantity", "transfer")
    search_fields = ("item__sku", "item__name", "location__section__warehouse__name", "location__section__name")
    list_display_links = None

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("item", "location__section__warehouse__owner")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description="Warehouse / section")
    def section(self, obj):
        return obj.location.section

    def get_list_display(self, request):
        if not request.user.has_perm("stock.change_warehousebalance"):
            return self.list_display[:-1]
        return self.list_display

    @admin.display(description="Transfer")
    def transfer(self, obj):
        if obj.quantity > 0:
            url = reverse("admin:stock_warehousebalance_transfer", args=[obj.pk])
            return format_html('<a class="btn btn-sm btn-outline-primary" href="{}">Transfer</a>', url)
        return ""

    def get_urls(self):
        return [
            path("<int:balance_id>/transfer/", self.admin_site.admin_view(self.transfer_view),
                 name="stock_warehousebalance_transfer"),
        ] + super().get_urls()

    def transfer_view(self, request, balance_id):
        if not request.user.has_perms(("stock.view_warehousebalance", "stock.change_warehousebalance")):
            raise PermissionDenied
        balance = get_object_or_404(self.get_queryset(request), pk=balance_id)
        form = TransferForm(request.POST if request.method == "POST" else None)
        form.fields["destination"].queryset = Section.objects.filter(
            warehouse__owner_id=balance.location.section.warehouse.owner_id
        ).exclude(ledger_location=balance.location).select_related("warehouse__owner")
        if request.method == "POST" and form.is_valid():
            data = form.cleaned_data
            try:
                transfer_stock(
                    user=request.user, balance_id=balance.pk, destination_id=data["destination"].pk,
                    quantity=data["quantity"], request_id=data["request_id"],
                )
            except ValidationError as error:
                form.add_error(None, error)
            else:
                self.message_user(request, "Stock transferred.", messages.SUCCESS)
                return redirect("admin:stock_warehousebalance_changelist")
        return TemplateResponse(request, "admin/stock/transfer.html", {
            **self.admin_site.each_context(request), "title": "Transfer stock", "balance": balance, "form": form,
        })


class ItemTypeForm(forms.ModelForm):
    item_preview = forms.CharField(label="Item", required=False, disabled=True)
    schema = {}

    class Meta:
        model = ItemType
        fields = ("owner", "code")

    class Media:
        js = ("stock/item-preview.js",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["item_preview"].widget.attrs["data-display-as"] = self.schema["display_as"]
        if self.instance.pk:
            self.initial.update(self.instance.description_values)
            self.initial["item_preview"] = self.instance.display_name

    def clean(self):
        data = super().clean()
        values = dict(self.instance.meta_json)
        for key in self.schema:
            if key in ("code", "display_as") or key not in data:
                continue
            value = data[key]
            values[key] = int(value) if isinstance(value, float) and value.is_integer() else value
        self.instance.meta_json = values
        self.instance.code = data.get("code", self.instance.code)
        if data.get("owner"):
            self.instance.owner = data["owner"]
        if self.instance.owner_id and not self.instance.display_name:
            self.add_error(None, "The display template must produce an item name.")
        return data


class InventoryForm(forms.Form):
    date = forms.DateField(initial=timezone.localdate, widget=forms.DateInput(attrs={"type": "date"}))
    qty = forms.DecimalField(label="Qty", max_digits=18, decimal_places=4, min_value=0.0001)
    type = forms.ChoiceField(
        choices=[("manual", "Manual"), ("fromJobOrder", "From Job Order")],
        initial="manual", widget=forms.HiddenInput,
    )
    job_id = forms.ModelChoiceField(
        label="JobID", queryset=Order.objects.none(), required=False, widget=forms.HiddenInput,
    )
    request_id = forms.UUIDField(initial=uuid4, widget=forms.HiddenInput)

    def __init__(self, *args, item_type, user, **kwargs):
        super().__init__(*args, **kwargs)
        if user.has_perms(("stock.view_order", "stock.add_completion")):
            self.fields["job_id"].queryset = Order.objects.filter(
                owner_id=item_type.owner_id, kind=Order.Kind.JOB, lines__item=item_type.item_id
            ).distinct().order_by("-date", "-pk")
        else:
            self.fields["type"].choices = [("manual", "Manual")]
            self.fields["job_id"].disabled = True

    def clean(self):
        data = super().clean()
        if data.get("type") == "fromJobOrder" and not data.get("job_id"):
            self.add_error("job_id", "Select the job that produced this item.")
        elif data.get("type") == "manual" and data.get("job_id"):
            self.add_error("job_id", "Clear JobID for a manual entry.")
        return data


class InventoryUnpostForm(forms.Form):
    unpost_pin = UnpostPinField()
    reason = forms.CharField(label="Reason", max_length=500, widget=forms.Textarea(attrs={"rows": 3}))


@admin.register(ItemType)
class ItemTypeAdmin(OwnerAdmin):
    change_form_template = "admin/stock/itemtype/change_form.html"
    list_display = ("code", "display_name")
    search_fields = ("code", "item__name", "meta_json__description")
    inlines = [RateInline]

    def get_urls(self):
        return [
            path(
                "<int:object_id>/inventory/<int:entry_id>/unpost/",
                self.admin_site.admin_view(self.unpost_view),
                name="stock_itemtype_unpost",
            ),
        ] + super().get_urls()

    def unpost_view(self, request, object_id, entry_id):
        item_type = get_object_or_404(self.get_queryset(request), pk=object_id)
        entry = get_object_or_404(inventory_entries(item_type), pk=entry_id)
        if not self.has_change_permission(request, item_type) or (
            entry.kind != "manual_entry" and not request.user.has_perms(("stock.view_order", "stock.add_completion"))
        ):
            raise PermissionDenied
        back = reverse("admin:stock_itemtype_change", args=[item_type.pk]) + "?tab=inventory"
        if hasattr(entry, "inventory_reversal"):
            self.message_user(request, "This entry has already been unposted.", messages.WARNING)
            return redirect(back)
        form = InventoryUnpostForm(request.POST if request.method == "POST" else None)
        if request.method == "POST" and form.is_valid():
            try:
                unpost_inventory(
                    user=request.user, item_type_id=item_type.pk, entry_id=entry.pk,
                    pin=form.cleaned_data["unpost_pin"],
                    reason=form.cleaned_data["reason"],
                )
            except ValidationError as error:
                form.add_error(None, error)
            except ObjectDoesNotExist:
                form.add_error(None, "The original inventory entry could not be verified.")
            else:
                self.message_user(request, "Inventory entry unposted.", messages.SUCCESS)
                return redirect(back)
        return TemplateResponse(request, "admin/stock/itemtype/unpost.html", {
            **self.admin_site.each_context(request), "title": "Unpost inventory",
            "item_type": item_type, "entry": entry, "form": form, "back": back,
        })

    def inventory_history(self, request, item_type):
        movements = inventory_entries(item_type).select_related(
            "location__section__warehouse", "inventory_reversal"
        ).order_by("-date", "-pk")
        page = Paginator(movements, 20).get_page(request.GET.get("history_page"))
        if request.user.has_perm("stock.view_order"):
            completion_ids = {}
            for entry in page:
                if entry.kind == "stock_job":
                    value = entry.reference.removeprefix("stock:completion:")
                    if value.isdecimal():
                        completion_ids[entry.pk] = int(value)
            completions = Completion.objects.filter(
                line__order__owner_id=item_type.owner_id, line__item_id=item_type.item_id,
            ).select_related("line__order").in_bulk(completion_ids.values())
            for entry in page:
                completion = completions.get(completion_ids.get(entry.pk))
                if completion:
                    entry.job = completion.line.order
        return page

    def change_view(self, request, object_id, form_url="", extra_context=None):
        item_type = get_object_or_404(self.get_queryset(request), pk=object_id)
        adding_stock = request.method == "POST" and "_add_inventory" in request.POST
        if not self.has_change_permission(request, item_type) or not item_type.item.active:
            if adding_stock:
                raise PermissionDenied
            return super().change_view(request, object_id, form_url, extra_context)
        inventory = InventoryForm(
            request.POST if adding_stock else None, item_type=item_type, user=request.user,
        )
        if adding_stock and inventory.is_valid():
            data = inventory.cleaned_data
            try:
                add_inventory(
                    user=request.user, item_type_id=item_type.pk, day=data["date"],
                    quantity=data["qty"], entry_type=data["type"],
                    job_id=data["job_id"].pk if data["job_id"] else None, request_id=data["request_id"],
                )
            except ValidationError as error:
                inventory.add_error(None, error)
            except ObjectDoesNotExist:
                inventory.add_error(None, "The item or job is no longer available. Reload the page.")
            else:
                self.message_user(request, "Inventory recorded.", messages.SUCCESS)
                return redirect(reverse("admin:stock_itemtype_change", args=[item_type.pk]) + "?tab=inventory")
        section = profile_for(request).default_warehouse.default_section
        balance = WarehouseBalance.objects.filter(
            item_id=item_type.item_id, location_id=section.ledger_location_id
        ).first()
        context = {
            **(extra_context or {}), "inventory_form": inventory, "inventory_section": section,
            "inventory_qty": balance.quantity if balance else 0, "inventory_item": item_type,
            "inventory_history": self.inventory_history(request, item_type),
            "can_unpost_orders": request.user.has_perms(("stock.view_order", "stock.add_completion")),
            "inventory_active": request.method == "GET" and request.GET.get("tab") == "inventory",
        }
        if adding_stock:
            return TemplateResponse(request, "admin/stock/itemtype/inventory.html", {
                **self.admin_site.each_context(request), **context, "title": "Add inventory",
            })
        return super().change_view(request, object_id, form_url, context)

    def get_fields(self, request, obj=None):
        profile = profile_for(request)
        if not profile:
            return ("owner", "code")
        schema = profile.owner.stock_item_description_field
        return ("owner", "code", *(key for key in schema if key not in ("code", "display_as")), "item_preview")

    def get_form(self, request, obj=None, **kwargs):
        profile = profile_for(request)
        if not profile:
            raise PermissionDenied
        schema = profile.owner.stock_item_description_field
        fields = {"schema": schema}
        for key, kind in schema.items():
            if key in ("code", "display_as"):
                continue
            field = forms.FloatField if kind == "number" else forms.CharField
            fields[key] = field(label=key.replace("_", " ").capitalize())
        kwargs["form"] = type("CompanyItemTypeForm", (ItemTypeForm,), fields)
        return super().get_form(request, obj, **kwargs)

    def get_readonly_fields(self, request, obj=None):
        return ("code",) if obj else ()


class LineInline(admin.TabularInline):
    model = OrderLine
    extra = 0
    min_num = 1
    formfield_overrides = {
        models.TextField: {"widget": forms.Textarea(attrs={"rows": 2})},
    }

    def get_formset(self, request, obj=None, **kwargs):
        return super().get_formset(request, obj, validate_min=True, **kwargs)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "item":
            profile = profile_for(request)
            items = db_field.related_model.objects.filter(active=True)
            kwargs["queryset"] = (
                items.filter(itemtype__owner_id=profile.owner_id).distinct().order_by("name")
                if profile else items.none()
            )
            kwargs["label"] = "Store item"
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class JobCompletionForm(forms.Form):
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    section = forms.ModelChoiceField(queryset=Section.objects.none())
    request_id = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, order, profile, day, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["section"].queryset = Section.objects.filter(
            warehouse__owner=order.owner
        ).select_related("warehouse__owner")
        self.initial.update(
            date=day, request_id=uuid4(),
            section=profile.default_warehouse.default_section,
        )


class CompletionForm(JobCompletionForm):
    line = forms.ModelChoiceField(queryset=OrderLine.objects.none())
    quantity = forms.DecimalField(max_digits=18, decimal_places=4, min_value=0.0001)
    field_order = ("line", "quantity", "date", "section", "request_id")

    def __init__(self, *args, order, **kwargs):
        super().__init__(*args, order=order, **kwargs)
        self.fields["line"].queryset = order.lines.select_related("item")


@admin.register(Order)
class OrderAdmin(OwnerAdmin):
    fields = ("kind", "order_number", "date", "supplier")
    readonly_fields = ("order_number",)
    inlines = [LineInline]
    list_display = ("number", "kind", "date", "performed_by", "status", "progress", "print_job")
    list_filter = ("kind", "date")
    search_fields = ("number", "supplier__name")

    @admin.display(description="Number")
    def order_number(self, obj):
        return obj.number if obj and obj.pk else "Assigned on save"

    @admin.display(description="Print", empty_value="")
    def print_job(self, obj):
        if obj.kind != Order.Kind.JOB:
            return None
        url = reverse("admin:stock_order_print", args=[obj.pk])
        return format_html('<a class="btn btn-sm btn-outline-primary" href="{}" target="_blank">Print job order</a>', url)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "supplier":
            kwargs["queryset"] = db_field.related_model.objects.order_by("name", "pk")
            kwargs["empty_label"] = "Owner (in-house)"
            kwargs["help_text"] = "Choose a customer, or leave blank for work done by the owner."
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.owner_id = profile_for(request).owner_id
        if obj.supplier_id:
            obj.legacy_supplier = None
        super().save_model(request, obj, form, change)

    @admin.display(description="Supplier")
    def performed_by(self, obj):
        return obj.performed_by

    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        initial.setdefault("kind", Order.Kind.JOB)
        return initial

    def changelist_view(self, request, extra_context=None):
        if request.GET.get("kind") == Order.Kind.JOB:
            extra_context = {**(extra_context or {}), "title": "Job Orders"}
        return super().changelist_view(request, extra_context)

    def get_queryset(self, request):
        pending = OrderLine.objects.filter(order=OuterRef("pk")).annotate(
            done=Sum("completions__quantity", filter=Q(completions__inventory_reversal__isnull=True), default=0)
        ).filter(done__lt=F("quantity"))
        queryset = super().get_queryset(request).select_related("supplier", "legacy_supplier").annotate(
            incomplete=Exists(pending)
        )
        if request.method == "POST" and request.resolver_match.url_name == "stock_order_change":
            return queryset.select_for_update(of=("self",))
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

    def has_delete_permission(self, request, obj=None):
        return (
            obj is not None and obj.kind == Order.Kind.JOB
            and request.user.has_perm("stock.delete_order")
            and not Completion.objects.filter(line__order=obj).exists()
        )

    def delete_model(self, request, obj):
        locked = self.get_queryset(request).select_for_update(of=("self",)).get(pk=obj.pk)
        if not self.has_delete_permission(request, locked):
            raise PermissionDenied
        super().delete_model(request, locked)

    def get_urls(self):
        return [
            path("<int:order_id>/print/", self.admin_site.admin_view(self.print_view),
                 name="stock_order_print"),
            path("<int:order_id>/progress/", self.admin_site.admin_view(self.progress_view),
                 name="stock_order_progress"),
        ] + super().get_urls()

    def print_view(self, request, order_id):
        order = get_object_or_404(
            self.get_queryset(request).select_related("owner"), pk=order_id, kind=Order.Kind.JOB,
        )
        if not self.has_view_permission(request, order):
            raise PermissionDenied
        return TemplateResponse(request, "admin/stock/job_print.html", {
            "order": order, "lines": order.lines.select_related("item").order_by("pk"),
        })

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
        finish = None
        finishing = request.POST.get("action") == "complete"
        if request.user.has_perm("stock.add_completion"):
            profile = profile_for(request)
            form = CompletionForm(
                request.POST if request.method == "POST" and not finishing else None,
                order=order, profile=profile, day=day,
            )
            if order.kind == Order.Kind.JOB:
                finish = JobCompletionForm(
                    request.POST if finishing else None, order=order, profile=profile, day=today,
                    prefix="finish",
                )
        if request.method == "POST":
            submitted = finish if finishing else form
            if submitted is None:
                raise PermissionDenied
            if submitted.is_valid():
                data = submitted.cleaned_data
                arguments = {
                    "user": request.user, "order_id": order.pk, "section_id": data["section"].pk,
                    "day": data["date"], "request_id": data["request_id"],
                }
                try:
                    if finishing:
                        count = complete_job(**arguments)
                        message = "Job completed and remaining quantities added to stock." if count else "Job already completed."
                    else:
                        record_completion(**arguments, line_id=data["line"].pk, quantity=data["quantity"])
                        message = "Completion recorded in stock."
                except (ValidationError, ObjectDoesNotExist) as error:
                    submitted.add_error(None, error if isinstance(error, ValidationError) else "Reload the order.")
                else:
                    self.message_user(request, message, messages.SUCCESS)
                    return redirect(f"{request.path}?date={data['date'].isoformat()}")
        lines = order.progress_on(day)
        tabs = {"progress": "Progress"}
        if form and (order.incomplete or form.errors or (finish and finish.errors)):
            tabs["record"] = "Record completion"
            if finish:
                tabs["finish"] = "Complete job"
        tabs["history"] = "Stock history"
        active_tab = request.GET.get("tab", "progress")
        if request.method == "POST":
            active_tab = "finish" if finishing else "record"
        return TemplateResponse(request, "admin/stock/progress.html", {
            **self.admin_site.each_context(request),
            "title": str(order), "order": order, "lines": lines, "day": day, "today": today,
            "tabs": tabs, "active_tab": active_tab if active_tab in tabs else "progress",
            "completed": bool(lines) and all(line.remaining == 0 for line in lines),
            "entries": Completion.objects.filter(line__order=order, date__lte=day)
                .select_related("line__item", "section__warehouse__owner", "recorded_by", "inventory_reversal")
                .order_by("-date", "-pk"),
            "form": form, "finish": finish,
        })
