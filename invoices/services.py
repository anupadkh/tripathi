from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from django.db import transaction
from rest_framework import serializers
from .models import Invoice, InvoiceAccount, Items, InvoiceCounter, InvNum, Term, UserSystem
from operations.models import IdempotencyRecord, PostingLock
from operations.stock.billing import reconcile
from operations.stock.models import InvoiceAllocation, ItemType, Section
from operations.services import audit, money


PRODUCT_FIELDS = {
    "foam": {"grade", "density", "length", "breadth", "height", "mm"},
    "mattress": {"length_in", "width_in", "height_in", "fabric_weave", "material_design"},
    "sofa": {"configuration", "width_mm", "depth_mm", "height_mm", "fabric", "finish"},
    "pe_foam": {"grade", "thickness_mm", "width_mm", "roll_length_m"},
}


def unpost_profile(user, owner_id):
    if owner_id and user.has_perms(("invoices.view_invoice", "invoices.change_invoice")):
        return UserSystem.objects.filter(
            user=user, owner_id=owner_id, invoice_unpost=UserSystem.InvoiceUnpost.APPROVE
        ).first()
    return None


def can_unpost_legacy_invoice(invoice):
    return (
        invoice.source == "legacy"
        and invoice.status == "posted"
        and invoice.is_posted
        and (not invoice.paid_amount or invoice.payment_account_id)
        and not invoice.allocations.filter(reversed=False).exists()
    )


@transaction.atomic
def unpost_legacy_invoice(invoice_id, user, reason, return_items=False, *, pin):
    invoice = Invoice.objects.select_for_update().get(pk=invoice_id)
    profile = unpost_profile(user, invoice.owner_id)
    if not profile:
        raise serializers.ValidationError("You do not have permission to unpost this bill.")
    if error := invoice.owner.unpost_pin_error(pin):
        raise serializers.ValidationError(error)
    if not can_unpost_legacy_invoice(invoice):
        raise serializers.ValidationError(
            "Only posted legacy bills without payments or active allocations can be unposted."
        )
    invoice.is_posted = False
    invoice.status = "draft"
    invoice.revision += 1
    invoice.save(update_fields=["is_posted", "status", "revision"])
    stock = reconcile(invoice, user, [], returning=True) if return_items else {}
    audit(user, invoice, "legacy_unpost", {"reason": reason, "return_items": return_items, **stock})
    return invoice


class AllocationSerializer(serializers.Serializer):
    section = serializers.IntegerField(min_value=1)
    quantity = serializers.DecimalField(max_digits=18, decimal_places=4, min_value=Decimal(".0001"))


class LegacyLineSerializer(serializers.Serializer):
    id = serializers.CharField(required=False, allow_blank=True)
    rate_refetched = serializers.BooleanField(default=False)
    warehouse_code = serializers.CharField(required=False, allow_blank=True, max_length=80)
    allocations = AllocationSerializer(many=True, required=False)
    meta_description = serializers.DictField(required=False)
    density = serializers.CharField(
        max_length=30, allow_blank=True, required=False, default=""
    )
    description = serializers.CharField(allow_blank=True, required=False, default="")
    length = serializers.DecimalField(
        max_digits=18, decimal_places=4, min_value=0, default=0
    )
    breadth = serializers.DecimalField(
        max_digits=18, decimal_places=4, min_value=0, default=0
    )
    height = serializers.DecimalField(
        max_digits=18, decimal_places=4, min_value=0, default=0
    )
    mm = serializers.DecimalField(
        max_digits=18, decimal_places=4, min_value=0, default=0
    )
    rate = serializers.DecimalField(
        max_digits=18, decimal_places=4, min_value=0, default=0
    )
    calculated_rate = serializers.DecimalField(
        max_digits=18, decimal_places=4, min_value=0, default=0
    )
    qty = serializers.DecimalField(
        max_digits=18, decimal_places=4, min_value=Decimal(".0001")
    )
    taxable = serializers.BooleanField()
    tax_include = serializers.BooleanField()


def stock_selection(invoice, row, day, old_line):
    rate_refetched = row.pop("rate_refetched")
    code = row.get("warehouse_code", old_line.warehouse_code if old_line else "")
    row["warehouse_code"] = code
    selections = row.pop("allocations", None)
    if not code:
        if selections:
            raise serializers.ValidationError("Choose an item code before assigning stock.")
        return []
    item_type = ItemType.objects.filter(owner_id=invoice.owner_id, code=code, item__active=True).first()
    if not item_type:
        raise serializers.ValidationError(f"Unknown warehouse item code {code}.")
    if selections is None and old_line and old_line.warehouse_code == code:
        selections = list(old_line.stock_allocations.values("section", "quantity"))
    if not selections or sum(entry["quantity"] for entry in selections) != row["qty"]:
        raise serializers.ValidationError(f"Allocate the full quantity of {code} to warehouse sections.")
    sections = Section.objects.filter(warehouse__owner_id=invoice.owner_id).in_bulk(
        entry["section"] for entry in selections
    )
    if len(sections) != len(selections):
        raise serializers.ValidationError("Use distinct sections belonging to this company.")
    if rate_refetched or not old_line or old_line.warehouse_code != code or invoice.date != day:
        rate = item_type.rate_on(day)
        if rate:
            row["rate"] = Decimal(str(rate.rate)).quantize(Decimal(".0001"), rounding=ROUND_HALF_UP)
        elif not row["rate"] and not row["calculated_rate"]:
            raise serializers.ValidationError(f"Enter a rate for {code}.")
    row["unit"] = item_type.item.unit
    return [(item_type, sections[entry["section"]], entry["quantity"]) for entry in selections]


def line_rate(row, layout):
    if layout == "mattress":
        if row["length"] and row["breadth"]:
            area = row["length"] * row["breadth"] / Decimal("144")
            row["mm"] = area
            return area * row["rate"]
        if row["warehouse_code"]:
            raise serializers.ValidationError("Enter mattress length and width in inches.")
    elif layout == "foam":
        mm = row["length"] * row["breadth"] * row["height"] / Decimal("2592")
        row["mm"] = mm or row["mm"]
        if row["mm"] * row["rate"] > 0:
            return row["mm"] * row["rate"]
    elif row["rate"]:
        return row["rate"]
    return row["calculated_rate"]


def line_description(row, layout, allocations, old_line):
    metadata = row.get("meta_description", {})
    if metadata and (
        set(metadata) != {"family", "version", "details"} or metadata["version"] != 1
        or metadata["family"] != layout or not isinstance(metadata["details"], dict)
    ):
        raise serializers.ValidationError("Invalid product description for this invoice layout.")
    if not allocations and not metadata and layout not in ("mattress", "sofa"):
        return {}
    details = dict(metadata.get("details", {}))
    if allocations:
        item_type = allocations[0][0]
        if old_line and old_line.warehouse_code == item_type.code:
            details = {**old_line.meta_description.get("details", {}), **details}
        else:
            measurement = item_type.invoice_details()["measurement"]
            details = {
                **{key: value for key, value in measurement.items() if key in PRODUCT_FIELDS[layout] | {"unit"}},
                **details,
            }
        if not row["description"]:
            row["description"] = item_type.display_name
    if layout == "mattress":
        for key, field in (("length_in", "length"), ("width_in", "breadth"), ("height_in", "height")):
            if row[field]:
                details[key] = float(row[field])
        if allocations and not details.get("height_in"):
            raise serializers.ValidationError("Enter the mattress height in inches.")
    if layout == "sofa":
        for key, field in (("width_mm", "length"), ("depth_mm", "breadth"), ("height_mm", "height")):
            if row[field]:
                details[key] = float(row[field])
        if allocations and not details.get("configuration"):
            raise serializers.ValidationError("Choose a furniture configuration.")
    if layout == "pe_foam" and allocations:
        required = ["thickness_mm", "width_mm"]
        if row["unit"].lower() == "roll":
            required.append("roll_length_m")
        if any(not details.get(key) for key in required):
            raise serializers.ValidationError("Enter the PE Foam measurements.")
    if set(details) - (PRODUCT_FIELDS[layout] | {"unit"}):
        raise serializers.ValidationError("Unknown measurement for this product family.")
    for key, value in details.items():
        if key in {"unit", "grade", "fabric", "finish", "fabric_weave", "material_design", "configuration", "density"}:
            if not isinstance(value, str):
                raise serializers.ValidationError(f"Enter text for {key}.")
        elif not isinstance(value, (float, int)) or isinstance(value, bool) or not 0 < value < 1e14:
            raise serializers.ValidationError(f"Enter a positive measurement for {key}.")
    if not details:
        return {}
    return {"version": 1, "family": layout, "details": details}


@transaction.atomic
def save_legacy_invoice(invoice, year, user, raw_lines, details):
    key = details.get("request_id")
    if key:
        key = "legacy:" + str(serializers.UUIDField().run_validation(key))
        fingerprint = sha256(json.dumps(
            [invoice.owner_id, invoice.issued_for_id, invoice.pk, raw_lines,
             {k: v for k, v in details.items() if k != "shortage_confirmation"}],
            sort_keys=True,
        ).encode()).hexdigest()
        PostingLock.objects.get_or_create(pk=1)
        PostingLock.objects.select_for_update().get(pk=1)
        prior = IdempotencyRecord.objects.filter(user=user, key=key).first()
        if prior:
            if prior.request_hash != fingerprint:
                raise serializers.ValidationError("This submission has already been used. Reload the bill.")
            previous = Invoice.objects.filter(pk=prior.response["invoice_id"], owner_id=invoice.owner_id).first()
            if not previous or not previous.is_posted:
                raise serializers.ValidationError("This bill has changed. Reload it before saving.")
            return previous
    # Validate every line before modifying the invoice or counter.
    line_serializer = LegacyLineSerializer(data=raw_lines, many=True)
    line_serializer.is_valid(raise_exception=True)
    if not line_serializer.validated_data:
        raise serializers.ValidationError("Add at least one line.")
    date = serializers.DateField().run_validation(details.get("date"))
    discount = serializers.DecimalField(
        max_digits=18, decimal_places=2, min_value=0
    ).run_validation(details.get("discount", 0))
    paid = serializers.DecimalField(
        max_digits=18, decimal_places=2, min_value=0
    ).run_validation(details.get("paid", 0))
    # The legacy form uses the term for numbering, independent of the bill date.
    if not year:
        terms = Term.objects.order_by("-start_date", "-pk")
        year = terms.filter(start_date__lte=date, end_date__gte=date).first() or terms.first()
        if not year:
            raise serializers.ValidationError("Create a fiscal year for invoice numbering.")
    if invoice.pk:
        invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
        if invoice.source == "api" or invoice.is_posted:
            raise serializers.ValidationError(
                "Posted/API invoices cannot be edited through the legacy form."
            )
    existing = {str(item.pk): item for item in invoice.items_set.all()} if invoice.pk else {}
    prepared = []
    subtotal = Decimal("0")
    taxable_base = Decimal("0")
    for row in line_serializer.validated_data:
        row = dict(row)
        line_id = row.pop("id", None)
        old_line = existing.pop(line_id, None)
        if line_id and not old_line:
            raise serializers.ValidationError("Invalid or duplicate invoice line.")
        allocations = stock_selection(invoice, row, date, old_line)
        if old_line and "meta_description" not in row and old_line.warehouse_code == row["warehouse_code"]:
            row["meta_description"] = old_line.meta_description
        row["meta_description"] = line_description(row, invoice.layout, allocations, old_line)
        rate = line_rate(row, invoice.layout)
        rate = rate.quantize(Decimal(".0001"), rounding=ROUND_HALF_UP)
        amount = money(rate * row["qty"])
        base = (
            money(amount / Decimal("1.13"))
            if row["taxable"] and row["tax_include"]
            else amount
        )
        subtotal += base
        if row["taxable"]:
            taxable_base += base
        row.update(
            mm=float(row["mm"]),
            length=float(row["length"]),
            breadth=float(row["breadth"]),
            height=float(row["height"]),
            calculated_rate=rate,
            price=base,
        )
        prepared.append((row, allocations))
    if discount > subtotal:
        raise serializers.ValidationError("Discount exceeds subtotal.")
    tax = money(
        (taxable_base - (discount * taxable_base / subtotal if subtotal else 0))
        * Decimal(".13")
    )
    final = money(subtotal - discount + tax)
    if details.get("payment_account"):
        account = InvoiceAccount.objects.filter(
            owner_id=invoice.owner_id, active=True,
            pk=serializers.IntegerField(min_value=1).run_validation(details["payment_account"]),
        ).select_related("bank").first()
        if not account or (account.kind == "qr" and (
            not account.bank_id or not account.bank.active or account.bank.owner_id != invoice.owner_id
        )):
            raise serializers.ValidationError("Choose an active payment account for this company.")
        invoice.payment_account = account
        invoice.payment_label = str(account)
        invoice.payment_reference = serializers.CharField(max_length=100, allow_blank=True).run_validation(
            details.get("payment_reference", "")
        )
        paid = Decimal(0) if account.kind == "credit" else final
    if paid > final:
        raise serializers.ValidationError("Paid amount exceeds invoice total.")
    Term.objects.select_for_update().get(pk=year.pk)
    if not invoice.pk:
        invoice.save()
        counter, _ = InvoiceCounter.objects.get_or_create(term=year)
        counter.count += 1
        counter.save()
        InvNum.objects.create(invoice=invoice, num=counter.count)
    invoice.issued_by = user
    invoice.fiscal_year = year
    invoice.date = date
    invoice.discount = discount
    invoice.paid_amount = paid
    invoice.total = final
    invoice.tax = tax
    invoice.to_pay = final - paid
    invoice.notes = details.get("notes", "")
    invoice.vat_bill_no = details.get("vat", "")
    invoice.is_vat = bool(invoice.vat_bill_no and invoice.vat_bill_no.strip())
    invoice.is_posted = True
    invoice.revision += 1
    invoice.save()
    invoice.items_set.all().delete()
    for row, allocations in prepared:
        line = Items.objects.create(invoice=invoice, **row)
        for item_type, section, quantity in allocations:
            InvoiceAllocation.objects.create(line=line, item_type=item_type, section=section, quantity=quantity)
    stock = reconcile(
        invoice, user, [entry for row, allocations in prepared for entry in allocations],
        confirmation=details.get("shortage_confirmation", ""),
        submission=key,
    )
    audit(user, invoice, "legacy_post", stock)
    if key:
        IdempotencyRecord.objects.create(
            user=user, key=key, request_hash=fingerprint, response={"invoice_id": invoice.pk}
        )
    return invoice
