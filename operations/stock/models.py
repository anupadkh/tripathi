import re
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q, Sum
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from invoices.models import Customer, InvoiceAccount, Items, Owner
from operations.models import Location, NONNEGATIVE, POSITIVE, StockBalance, StockItem, StockMovement, qty_field


class Warehouse(models.Model):
    DEFAULT_CODE = "DEFAULT"
    owner = models.ForeignKey(Owner, on_delete=models.PROTECT, related_name="warehouses")
    name = models.CharField(max_length=100)
    location = models.CharField(max_length=200, blank=True)
    code = models.CharField(max_length=32)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "code"], name="stock_owner_warehouse_code"),
        ]

    def __str__(self):
        return f"{self.owner} / {self.name} ({self.code})"

    @property
    def default_section(self):
        return self.sections.get(is_default=True)

    @transaction.atomic
    def save(self, *args, **kwargs):
        creating = self._state.adding
        super().save(*args, **kwargs)
        if creating:
            self.sections.create(name=Section.DEFAULT_NAME, is_default=True)


class Section(models.Model):
    DEFAULT_NAME = "FromJob (Order)"
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="sections")
    name = models.CharField(max_length=80)
    is_default = models.BooleanField(default=False, editable=False)
    ledger_location = models.OneToOneField(Location, on_delete=models.PROTECT, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["warehouse", "name"], name="stock_warehouse_section_name"),
            models.UniqueConstraint(
                fields=["warehouse"], condition=Q(is_default=True), name="stock_one_default_section"
            ),
        ]

    def __str__(self):
        return f"{self.warehouse} / {self.name}"

    @transaction.atomic
    def save(self, *args, **kwargs):
        location_name = f"Stock {self.warehouse_id} / {self.name}"
        if self._state.adding:
            self.ledger_location = Location.objects.create(name=location_name)
        elif self.ledger_location.name != location_name:
            self.ledger_location.name = location_name
            self.ledger_location.save(update_fields=["name"])
        super().save(*args, **kwargs)


@receiver(post_save, sender=Owner)
def create_default_warehouse(sender, instance, created, raw, **kwargs):
    if created and not raw:
        Warehouse.objects.create(owner=instance, name="Default", code=Warehouse.DEFAULT_CODE)
        for kind in (InvoiceAccount.Kind.CASH, InvoiceAccount.Kind.CREDIT):
            instance.invoice_accounts.create(kind=kind, name=kind.label)


class ItemType(models.Model):
    owner = models.ForeignKey(Owner, on_delete=models.PROTECT, related_name="item_types")
    code = models.CharField(max_length=80)
    item = models.ForeignKey(StockItem, on_delete=models.PROTECT)
    meta_json = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "code"], name="stock_owner_item_code"),
        ]

    @property
    def description_values(self):
        # Older catalogues stored dimensions under measurement.
        return {**self.meta_json.get("measurement", {}), **self.meta_json, "code": self.code}

    @property
    def display_name(self):
        values = self.description_values
        template = self.owner.stock_item_description_field["display_as"]
        return re.sub(r"\$([^$]+)\$", lambda match: str(values.get(match[1], "")), template).strip()

    def invoice_details(self):
        values = self.description_values
        measurement = dict(self.meta_json.get("measurement", {}))
        for key in self.owner.stock_item_description_field:
            if key not in ("code", "description", "display_as", "name") and key in values:
                measurement[key] = values[key]
        if self.owner.invoice_layout in ("mattress", "sofa") and "height" in measurement:
            height_key = "height_in" if self.owner.invoice_layout == "mattress" else "height_mm"
            measurement[height_key] = measurement.pop("height")
        return {
            "name": self.display_name,
            "description": values.get("description", ""),
            "measurement": measurement,
        }

    def clean(self):
        if not isinstance(self.meta_json, dict) or not isinstance(self.meta_json.get("measurement", {}), dict):
            raise ValidationError("Expected a product description object.")
        if self.owner_id and len(self.display_name) > 200:
            raise ValidationError("The displayed item name must fit within 200 characters.")

    @transaction.atomic
    def save(self, *args, **kwargs):
        if self._state.adding and not self.item_id:
            self.item = StockItem.objects.create(
                sku=f"stock-{uuid4()}", name=self.display_name, kind="finished",
                unit=self.description_values.get("unit") or "piece",
            )
        elif self.item_id and self.item.sku.startswith("stock-") and self.item.name != self.display_name:
            self.item.name = self.display_name
            self.item.save(update_fields=["name"])
        super().save(*args, **kwargs)

    def __str__(self):
        return self.display_name or self.code

    def rate_on(self, day):
        return self.rates.filter(effective_from_date__lte=day).order_by("-effective_from_date").first()


class ItemRate(models.Model):
    item_type = models.ForeignKey(ItemType, on_delete=models.PROTECT, related_name="rates")
    effective_from_date = models.DateField()
    rate = models.FloatField(validators=[NONNEGATIVE])
    description = models.CharField(max_length=250, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["item_type", "effective_from_date"], name="stock_item_rate_date"),
        ]


class StockPolicy(models.Model):
    owner = models.ForeignKey(Owner, on_delete=models.CASCADE, related_name="stock_policies")
    role = models.ForeignKey("auth.Group", on_delete=models.CASCADE)
    policy = models.CharField(max_length=6, choices=[("stop", "Stop"), ("warn", "Warn"), ("ignore", "Ignore")])

    class Meta:
        verbose_name_plural = "Stock policies"
        constraints = [
            models.UniqueConstraint(fields=["owner", "role"], name="stock_owner_role_policy"),
        ]

    def __str__(self):
        return f"{self.owner} · {self.role} · {self.get_policy_display()}"


class InvoiceAllocation(models.Model):
    line = models.ForeignKey(Items, on_delete=models.CASCADE, related_name="stock_allocations")
    item_type = models.ForeignKey(ItemType, on_delete=models.PROTECT)
    section = models.ForeignKey(Section, on_delete=models.PROTECT)
    quantity = qty_field(validators=[POSITIVE])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["line", "section"], name="stock_invoice_line_section"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="stock_invoice_quantity_positive"),
        ]


class WarehouseBalance(StockBalance):
    class Meta:
        proxy = True
        verbose_name_plural = "Warehouse balances"


class Order(models.Model):
    class Kind(models.TextChoices):
        JOB = "job", "Job Order"
        PURCHASE = "purchase", "Purchase Order"

    owner = models.ForeignKey(Owner, on_delete=models.PROTECT)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    number = models.CharField(max_length=64, editable=False)
    date = models.DateField(default=timezone.localdate)
    supplier = models.ForeignKey(Customer, on_delete=models.PROTECT, null=True, blank=True)
    legacy_supplier = models.ForeignKey(
        "operations.Supplier", on_delete=models.PROTECT, null=True, blank=True, editable=False
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "kind", "number"], name="stock_owner_order_number"),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} {self.number}"

    @property
    def performed_by(self):
        return self.supplier or self.legacy_supplier or "Owner (in-house)"

    @transaction.atomic
    def save(self, *args, **kwargs):
        if not self._state.adding or self.number:
            return super().save(*args, **kwargs)
        # Allocate the database ID before publishing the permanent order number.
        self.number = uuid4().hex
        super().save(*args, **kwargs)
        prefix = "JOB" if self.kind == self.Kind.JOB else "PO"
        self.number = f"{prefix}-{self.pk:06d}"
        if Order.objects.filter(owner=self.owner, kind=self.kind, number=self.number).exists():
            self.number += f"-{uuid4().hex[:8]}"
        super().save(update_fields=["number"])

    def progress_on(self, day):
        lines = list(
            self.lines.select_related("item").annotate(
                completed=Sum(
                    "completions__quantity",
                    filter=Q(completions__date__lte=day) & (
                        Q(completions__inventory_reversal__isnull=True)
                        | Q(completions__inventory_reversal__date__gt=day)
                    ),
                    default=0,
                )
            )
        )
        for line in lines:
            line.remaining = line.quantity - line.completed
        return lines


class OrderLine(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(StockItem, on_delete=models.PROTECT)
    quantity = qty_field(validators=[POSITIVE])
    remarks = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="stock_order_line_positive"),
        ]

    def __str__(self):
        return f"{self.item.sku} · {self.item} ({self.quantity} {self.item.unit})"

    def remaining_quantity(self):
        posted = self.completions.filter(inventory_reversal__isnull=True)
        return self.quantity - posted.aggregate(done=Sum("quantity", default=0))["done"]


class Completion(models.Model):
    line = models.ForeignKey(OrderLine, on_delete=models.PROTECT, related_name="completions")
    section = models.ForeignKey(Section, on_delete=models.PROTECT)
    date = models.DateField()
    quantity = qty_field(validators=[POSITIVE])
    recorded_by = models.ForeignKey("auth.User", on_delete=models.PROTECT)
    recorded_at = models.DateTimeField(auto_now_add=True)
    request_id = models.UUIDField(unique=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="stock_completion_positive"),
        ]


class InventoryReversal(models.Model):
    entry = models.OneToOneField(StockMovement, on_delete=models.PROTECT, related_name="inventory_reversal")
    completion = models.OneToOneField(
        Completion, null=True, blank=True, on_delete=models.PROTECT, related_name="inventory_reversal"
    )
    date = models.DateField(default=timezone.localdate)
    reason = models.CharField(max_length=500)
    recorded_by = models.ForeignKey("auth.User", on_delete=models.PROTECT)
    recorded_at = models.DateTimeField(auto_now_add=True)
