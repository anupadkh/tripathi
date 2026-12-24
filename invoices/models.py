from django.db import models
from django.core.exceptions import ValidationError as ModelValidationError
from django.contrib.auth.models import User
from django.contrib.auth.hashers import check_password, make_password
# from nepali_date.date import NepaliDate
import nepali_datetime as NepDate
from django.db.models import CheckConstraint, Q, F
from django.urls import reverse
from decimal import Decimal
import re
# Create your models here.

class ContactPerson(models.Model):
    name = models.CharField(max_length=300)
    phone = models.IntegerField(null=True, blank=True)
    address = models.CharField(max_length=300, null=True, blank=True)

    def __str__(self):
        return self.name

class CustomerMeta(models.Model):
    name = models.CharField(max_length=300, null=True, blank=True)
    address = models.CharField(max_length=300, null=True, blank=True)
    phone = models.IntegerField(null=True, blank=True)
    pan = models.IntegerField(null=True, blank=True)
    contact_person = models.ForeignKey(ContactPerson, null=True, blank=True, on_delete=models.SET_NULL)

    def __str__(self):
        return self.name


    class Meta:
        abstract = True

class Customer(CustomerMeta):
    class Type(models.TextChoices):
        COMPANY = "company", "Company"
        INDIVIDUAL = "individual", "Individual"

    customer_type = models.CharField(max_length=10, choices=Type.choices, default=Type.COMPANY)

    def posted_invoices(self, owner_id=None):
        return self.invoice_set.filter(status='posted', owner_id=owner_id)

    def addInvoice(self):
        return "<a class=\"button\" href=\"%s\" target='_blank'>Add Invoice</a>" % reverse('invoices:index_id_csid', kwargs={"id": 0, "cs_id":self.pk})

    # @property
    def remaining_pay(self, owner_id=None):
        opening = self.openingbalance_set.filter(owner_id=owner_id).order_by("term__start_date").first()
        sales = self.posted_invoices(owner_id).values_list("to_pay", flat=True)
        payments = self.payment_set.filter(owner_id=owner_id).values_list("amount", flat=True)
        return round(sum(value or 0 for value in sales) - sum(payments) + (opening.amount if opening else 0), 2)

    def fiscal_term_for(self, owner_id):
        opening = self.openingbalance_set.filter(owner_id=owner_id).select_related("term").order_by("-term__start_date").first()
        return opening.term if opening else None

    def arthik_remaining_pay(self, end_date=None, owner_id=None):
        openings = self.openingbalance_set.filter(owner_id=owner_id).select_related("term")
        if end_date:
            openings = openings.filter(term__start_date__lte=end_date)
        opening = openings.order_by("-term__start_date").first()
        dates = Q(date__lte=end_date) if end_date else Q()
        payments = self.payment_set.filter(owner_id=owner_id)
        if opening:
            dates &= Q(date__gte=opening.term.start_date)
            payments = payments.filter(Q(term__isnull=True) | Q(term=opening.term))
        sales = self.posted_invoices(owner_id).filter(dates).values_list("to_pay", flat=True)
        received = payments.filter(dates).values_list("amount", flat=True)
        return round(sum(value or 0 for value in sales) - sum(received) + (opening.amount if opening else 0), 2)

    @property
    def arthik_pending(self):
        return 'NPR {:,.2f}'.format(self.arthik_remaining_pay(),)

    @property
    def pay_due(self):
        return 'NPR {:,.2f}'.format(self.remaining_pay(),)


class Invoice(models.Model):
    owner = models.ForeignKey("Owner", on_delete=models.PROTECT, null=True, editable=False)
    layout = models.CharField(max_length=16, default="foam", editable=False)
    payment_account = models.ForeignKey("InvoiceAccount", on_delete=models.PROTECT, null=True, editable=False)
    payment_reference = models.CharField(max_length=100, blank=True, editable=False)
    payment_label = models.CharField(max_length=250, blank=True, editable=False)
    issued_for = models.ForeignKey(Customer, on_delete=models.PROTECT, null=True, blank=True)
    issued_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    is_posted = models.BooleanField(default=False)
    total = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    tax = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    paid_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True, default=0)
    date = models.DateField(null=True, blank=True)
    to_pay = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True, default=0)
    discount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True, default=0)
    notes = models.TextField(blank=True, null=True)
    vat_bill_no = models.CharField( verbose_name="Bill No" ,null=True, blank=True, max_length=500)
    is_vat = models.BooleanField(default=False)
    status = models.CharField(max_length=12, default='draft', choices=[(s, s) for s in ('draft', 'grouped', 'posted', 'cancelled')])
    source = models.CharField(max_length=12, default='legacy', editable=False)
    revision = models.PositiveIntegerField(default=1)
    fiscal_year = models.ForeignKey('Term', null=True, blank=True, on_delete=models.PROTECT)
    number = models.CharField(max_length=80, null=True, blank=True, unique=True)
    vat_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('13.00'))
    cancellation_reason = models.TextField(blank=True, default='')
    credit_bank_name = models.CharField(max_length=100, blank=True, default='')

    def __str__(self):
        try:
            return self.issued_for.name + " " + self.issued_by.name
        except:
            try:
                return self.issued_for.name
            except:
                return self.total

    def save(self, *args, **kwargs):
        if self.source == 'legacy':
            if self._state.adding or not self.is_posted:
                self.is_vat = bool(self.vat_bill_no and self.vat_bill_no.strip())
            if self.is_posted and self.status != 'cancelled':
                self.status = 'posted'
        super(Invoice, self).save(*args, **kwargs)



class Items(models.Model):
    meta_description = models.JSONField(default=dict, blank=True)
    warehouse_code = models.CharField(max_length=80, blank=True)
    density = models.CharField(null=True, blank=True, max_length=30)
    length = models.FloatField(null=True, blank=True)
    breadth =models.FloatField(null=True, blank=True)
    height = models.FloatField(null=True, blank=True)
    mm = models.FloatField(null=True, blank=True)
    rate = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    calculated_rate = models.DecimalField(max_digits=18, decimal_places=4)
    qty = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    price = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=20, default='piece')
    taxable = models.BooleanField()
    tax_include = models.BooleanField()
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE)

def default_stock_description():
    return {
        "code": "string", "description": "string", "height": "number",
        "display_as": "$code$ $height$",
    }


def validate_stock_description(value):
    if not isinstance(value, dict) or value.get("code") != "string":
        raise ModelValidationError('Include a "code" field of type "string".')
    template = value.get("display_as")
    if not isinstance(template, str) or not template.strip():
        raise ModelValidationError("Provide a display_as template.")
    for key, kind in value.items():
        if key == "display_as":
            continue
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", key) or key in {
            "owner", "item", "meta_json", "id", "pk", "item_preview", "media",
        }:
            raise ModelValidationError(f"Invalid field name: {key}")
        if kind not in ("string", "number"):
            raise ModelValidationError(f"{key} must be string or number.")
    placeholders = re.findall(r"\$([^$]+)\$", template)
    if not placeholders or any(key not in value or key == "display_as" for key in placeholders):
        raise ModelValidationError("Use defined field names between dollar signs in display_as.")
    if "$" in re.sub(r"\$[^$]+\$", "", template):
        raise ModelValidationError("Close each placeholder with a dollar sign.")


class Owner(CustomerMeta):
    class Layout(models.TextChoices):
        FOAM = "foam", "Foam"
        PE_FOAM = "pe_foam", "PE Foam"
        MATTRESS = "mattress", "Mattress"
        SOFA = "sofa", "Sofa / furniture"

    invoice_layout = models.CharField(max_length=16, choices=Layout.choices, default=Layout.FOAM)
    stock_item_description_field = models.JSONField(
        default=default_stock_description, validators=[validate_stock_description],
        help_text='Use "string" or "number" for each field. Example: '
                  '{"code":"string","description":"string","height":"number","display_as":"$code$ $height$"}',
    )
    info = models.CharField(max_length=100, null=True, blank=True)
    email = models.EmailField(null=True, blank=True)
    unpost_pin_hash = models.CharField(max_length=128, blank=True, editable=False)

    def set_unpost_pin(self, pin):
        if not re.fullmatch(r"[0-9]{4,8}", pin):
            raise ModelValidationError("Enter 4 to 8 digits for the unpost PIN.")
        self.unpost_pin_hash = make_password(pin)

    def unpost_pin_error(self, pin):
        if not self.unpost_pin_hash:
            return "Ask an administrator to set the company's unpost PIN first."
        if not check_password(pin, self.unpost_pin_hash):
            return "Incorrect unpost PIN."
        return None

class InvoiceAccount(models.Model):
    class Kind(models.TextChoices):
        CASH = "cash", "Cash"
        CREDIT = "credit", "Credit"
        BANK = "bank", "Bank transfer"
        QR = "qr", "Online / QR"

    owner = models.ForeignKey(Owner, on_delete=models.PROTECT, related_name="invoice_accounts")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    name = models.CharField(max_length=100)
    bank = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "name"], name="unique_owner_invoice_account"),
            models.UniqueConstraint(fields=["owner", "kind"], condition=Q(kind__in=["cash", "credit"]),
                                    name="unique_owner_cash_credit"),
        ]

    def clean(self):
        if self.kind == self.Kind.QR:
            if not self.bank_id or self.bank.kind != self.Kind.BANK or self.bank.owner_id != self.owner_id:
                raise ModelValidationError({"bank": "Choose a bank account from the same company."})
        elif self.bank_id:
            raise ModelValidationError({"bank": "Only online / QR channels link to a bank."})

    def __str__(self):
        label = f"{self.get_kind_display()} · {self.name}"
        return f"{label} → {self.bank.name}" if self.bank_id else label


class UserSystem(models.Model):
    class InvoiceUnpost(models.TextChoices):
        DENY = "deny", "Deny"
        APPROVE = "approve", "Approve"

    user = models.OneToOneField(User, on_delete=models.SET_NULL, null=True)
    owner = models.ForeignKey(Owner, on_delete=models.SET_NULL, null=True)
    invoice_unpost = models.CharField(
        "Unpost invoices and VAT invoices", max_length=7,
        choices=InvoiceUnpost.choices, default=InvoiceUnpost.APPROVE,
    )
    preferred_warehouse = models.ForeignKey(
        "stock.Warehouse", on_delete=models.SET_NULL, null=True, blank=True
    )

    def clean(self):
        if self.preferred_warehouse_id and self.preferred_warehouse.owner_id != self.owner_id:
            raise ModelValidationError({"preferred_warehouse": "Select a warehouse for this owner."})

    @property
    def default_warehouse(self):
        if not self.owner_id:
            return None
        if self.preferred_warehouse_id:
            return self.preferred_warehouse
        return self.owner.warehouses.get(code="DEFAULT")
    default_term = models.IntegerField(
        choices=((0, "Yes"), (1, "No")), default = 0
    )
    billing_term = models.ForeignKey('invoices.Term', on_delete=models.SET_NULL, null=True, blank=True)

class Payment(models.Model):
    owner = models.ForeignKey(Owner, on_delete=models.PROTECT, null=True, editable=False)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    payment_mode = models.IntegerField(choices=((1, "Cheque"), (2, "Cash"), (3,"Bank Transfer"), (4, "Internet Payment"), (5, "Transport"), (6, "Bank Deposit"), (7, "Goods Returned"), (8, "Discount")))
    date = models.DateField(null=True, blank=True)
    nepali_date = models.CharField(blank=True, max_length=20, default="")
    term = models.ForeignKey("Term", on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self):
        return "%s" % self.amount

    def save(self, *args, **kwargs):
        if self.nepali_date != "":
            # self.date = NepaliDate.to_english_date(NepaliDate(*self.nepali_date.split('-')))
            self.date = NepDate.date.to_datetime_date(NepDate.date(*tuple([int(x) for x in self.nepali_date.split('-')])))
        super(Payment, self).save(*args, **kwargs)

class Term(models.Model):
    start_date = models.DateField()
    end_date = models.DateField()
    title = models.CharField(max_length=300)

    def __str__(self):
        return self.title


    class Meta:
        constraints = [
            CheckConstraint(
                check = Q(end_date__gt=F('start_date')),
                name = 'check_start_date',
            ),
        ]

class OpeningBalance(models.Model):
    owner = models.ForeignKey(Owner, on_delete=models.PROTECT, null=True, editable=False)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
    amount = models.DecimalField("Opening Balance", max_digits=18, decimal_places=2)
    term = models.ForeignKey(Term, on_delete=models.CASCADE)


    def __str__(self):
        return "%s : %s" % (self.customer.name, self.amount)

    def save(self, *args, **kwargs):
        if self.id:
            super(OpeningBalance, self).save(*args, **kwargs)
        else:
            if self.amount == 0:
                self.amount = self.customer.remaining_pay(owner_id=self.owner_id)
            super(OpeningBalance, self).save(*args, **kwargs)

    class Meta:
        unique_together=('owner', 'customer', 'term')
        constraints = [
            models.UniqueConstraint(fields=["customer", "term"], condition=Q(owner__isnull=True),
                                    name="unique_unassigned_customer_term"),
        ]

    @property
    def term_start(self):
        return self.term.start_date

    @property
    def term_end(self):
        return self.term.end_date

    def invoices(self):
        return self.customer.posted_invoices(self.owner_id).filter(
                date__range=[self.term.start_date, self.term.end_date]
            )

    def payments(self):
        return self.customer.payment_set.filter(owner_id=self.owner_id).filter(
                (Q(date__range=[self.term.start_date, self.term.end_date]) & Q(term__isnull = True)) | Q(term = self.term)
            )



    @property
    def closing_due(self):
        return sum(self.invoices().values_list("to_pay", flat=True)) - \
            self.total_pay + \
            self.amount

    @property
    def total_sales(self):
        return sum(self.invoices().filter(is_vat=False).values_list("to_pay", flat=True))

    @property
    def total_vat_sales(self):
        return sum(self.invoices().filter(is_vat=True).values_list("to_pay", flat=True))

    @property
    def total_pay(self):
        return sum(self.payments().values_list('amount', flat=True))

    def payments_until(self, end_date):
        return self.customer.payment_set.filter(owner_id=self.owner_id).filter(
            (Q(date__range=[self.term.start_date, end_date]) & Q(term__isnull = True)) | Q(term = self.term)
        ).values_list('amount', flat=True)

    def sales_until(self, end_date):
        return self.customer.posted_invoices(self.owner_id).filter(
                date__range=[self.term.start_date, end_date]
            ).values_list("to_pay", flat=True)

class InvoiceCounter(models.Model):
    term = models.ForeignKey(Term, on_delete=models.CASCADE)
    count = models.IntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['term'], name='unique_invoice_counter_term'),
        ]

class InvNum(models.Model):
    invoice = models.OneToOneField(Invoice, on_delete = models.CASCADE)
    num = models.IntegerField(default=0)


    class Meta:
        verbose_name = "Invoice Number"
