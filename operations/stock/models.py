from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q, Sum
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from invoices.models import Owner
from operations.models import Location, POSITIVE, StockItem, Supplier, qty_field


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

    @transaction.atomic
    def save(self, *args, **kwargs):
        creating = self._state.adding
        super().save(*args, **kwargs)
        if creating:
            self.sections.create(name=Section.DEFAULT_NAME)


class Section(models.Model):
    DEFAULT_NAME = "FromJob (Order)"
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="sections")
    name = models.CharField(max_length=80)
    ledger_location = models.OneToOneField(Location, on_delete=models.PROTECT, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["warehouse", "name"], name="stock_warehouse_section_name"),
        ]

    def __str__(self):
        return f"{self.warehouse} / {self.name}"

    @transaction.atomic
    def save(self, *args, **kwargs):
        if self._state.adding:
            self.ledger_location = Location.objects.create(
                name=f"Stock {self.warehouse_id} / {self.name}"
            )
        super().save(*args, **kwargs)


@receiver(post_save, sender=Owner)
def create_default_warehouse(sender, instance, created, raw, **kwargs):
    if created and not raw:
        Warehouse.objects.create(owner=instance, name="Default", code=Warehouse.DEFAULT_CODE)


class Order(models.Model):
    class Kind(models.TextChoices):
        JOB = "job", "Job Order"
        PURCHASE = "purchase", "Purchase Order"

    owner = models.ForeignKey(Owner, on_delete=models.PROTECT)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    number = models.CharField(max_length=64)
    date = models.DateField(default=timezone.localdate)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "kind", "number"], name="stock_owner_order_number"),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} {self.number}"

    def clean(self):
        if self.kind == self.Kind.PURCHASE and not self.supplier_id:
            raise ValidationError({"supplier": "Choose a supplier for a purchase order."})
        if self.kind == self.Kind.JOB and self.supplier_id:
            raise ValidationError({"supplier": "Job orders do not have a supplier."})

    def progress_on(self, day):
        lines = list(
            self.lines.select_related("item").annotate(
                completed=Sum(
                    "completions__quantity", filter=Q(completions__date__lte=day), default=0
                )
            )
        )
        for line in lines:
            line.remaining = line.quantity - line.completed
        return lines


class OrderLine(models.Model):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="lines")
    item = models.ForeignKey(StockItem, on_delete=models.PROTECT)
    quantity = qty_field(validators=[POSITIVE])

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="stock_order_line_positive"),
        ]

    def __str__(self):
        return f"{self.item.sku} · {self.item} ({self.quantity} {self.item.unit})"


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
