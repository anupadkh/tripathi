from django.apps import apps
from django import forms
from django.contrib import admin, messages
from django.utils.html import format_html
from django.urls import path, reverse
from django.conf import settings
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin, GroupAdmin as BaseGroupAdmin
from django.contrib.auth.models import User, Group
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_http_methods
from rest_framework.exceptions import ValidationError
from .ownership import for_owner, owner_id_for, require_owner
from .forms import UnpostPinField
from operations.stock.billing import reconcile, returnable_stock
from operations.services import audit
from .services import can_unpost_legacy_invoice, unpost_profile, unpost_legacy_invoice
# from nepali_date.date import NepaliDate
import nepali_datetime as NepDate


allowed_list = [
    "ContactPerson", "Customer", "InvoiceCounter"
    ]

class OwnerScopedAdmin:
    def get_queryset(self, request):
        return for_owner(super().get_queryset(request), request)

    def has_add_permission(self, request, *args):
        return owner_id_for(request) is not None and super().has_add_permission(request, *args)


class CustomerHistoryInline(OwnerScopedAdmin, admin.TabularInline):
    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        profile = UserSystem.objects.filter(user=request.user).first()
        customer_id = request.resolver_match.kwargs.get("object_id") if request.resolver_match else None
        if not customer_id or not profile or profile.default_term == 1:
            return queryset
        opening = OpeningBalance.objects.filter(
            customer_id=customer_id, owner_id=profile.owner_id
        ).select_related("term").order_by("-term__start_date").first()
        if not opening:
            return queryset
        if self.model is OpeningBalance:
            return queryset.filter(pk=opening.pk)
        return queryset.filter(date__gte=opening.term.start_date)


class PaymentInline(CustomerHistoryInline):
    model = apps.get_model('invoices', model_name='Payment')
    extra = 1
    can_delete = False
    ordering = ('-date',)
    classes = ["tab-payment-inline", "collapse"]
    fields = ['nepali_date', 'amount', 'payment_mode', 'nep_date', 'date', 'term']
    readonly_fields = ['nep_date', 'edit_payment', 'delete_payment']

    def get_fields(self, request, obj=None):
        fields = list(super().get_fields(request, obj))
        if request.user.has_perm('invoices.change_payment'):
            fields.append('edit_payment')
        if request.user.has_perm('invoices.delete_payment'):
            fields.append('delete_payment')
        return fields

    @admin.display(description=_('Edit payment'), empty_value='')
    def edit_payment(self, obj):
        if obj.pk:
            url = reverse('admin:invoices_payment_change', args=[obj.pk])
            return format_html('<a class="btn btn-sm btn-outline-primary" href="{}">{}</a>', url, _('Edit'))
        return ''

    @admin.display(description=_('Delete payment'), empty_value='')
    def delete_payment(self, obj):
        if obj.pk:
            url = reverse('admin:invoices_payment_delete', args=[obj.pk])
            return format_html('<a class="btn btn-sm btn-outline-danger" href="{}">{}</a>', url, _('Delete'))
        return ''

    def nep_date(self, obj):
        try:
            # valid_dob = (self.date.split('-'))
            # return NepaliDate.to_nepali_date(obj.date)
            return NepDate.date.from_datetime_date(obj.date)
        except:
            return '-'
        return

    def get_queryset(self, request):
        return super().get_queryset(request).filter(receipt__isnull=True)


@admin.register(apps.get_model('invoices', model_name='Payment'))
class PaymentAdmin(OwnerScopedAdmin, admin.ModelAdmin):
    fields = ('customer', 'nepali_date', 'date', 'amount', 'payment_mode', 'term')
    readonly_fields = ('customer',)

    def get_model_perms(self, request):
        return {}

    def get_queryset(self, request):
        return super().get_queryset(request).filter(receipt__isnull=True)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return obj is not None and super().has_delete_permission(request, obj)

    def response_change(self, request, obj):
        response = super().response_change(request, obj)
        if '_save' in request.POST and request.user.has_perm('invoices.view_customer'):
            return redirect('admin:invoices_customer_change', obj.customer_id)
        return response

    def delete_model(self, request, obj):
        payment = self.get_queryset(request).select_for_update(of=("self",)).filter(pk=obj.pk).first()
        if payment is None or hasattr(payment, 'receipt'):
            raise PermissionDenied
        request.deleted_payment_customer_id = payment.customer_id
        super().delete_model(request, payment)

    def response_delete(self, request, obj_display, obj_id):
        response = super().response_delete(request, obj_display, obj_id)
        if request.user.has_perm('invoices.view_customer'):
            return redirect('admin:invoices_customer_change', request.deleted_payment_customer_id)
        return response

def is_legacy_invoice_draft(invoice):
    return invoice.source == 'legacy' and invoice.status == 'draft' and not invoice.is_posted


class InvoiceInline(CustomerHistoryInline):
    allow_unpost = False
    model = apps.get_model('invoices', model_name='Invoice')
    can_delete = False
    fields = ('Invoice','nep_date','is_posted', 'to_pay', 'total',)
    extra = 0
    show_change_link = True
    inline_actions = ['view']
    readonly_fields = ['Invoice', 'nep_date', 'is_posted', 'to_pay', 'total', 'edit_bill', 'delete_bill']
    ordering = ('-date',)
    classes = ["tab-invoice-inline","collapse"]

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request, obj=None):
        return False

    def get_fields(self, request, obj=None):
        fields = list(super().get_fields(request, obj))
        if request.user.has_perms(('invoices.view_invoice', 'invoices.change_invoice')):
            self.allow_unpost = bool(unpost_profile(request.user, owner_id_for(request)))
            fields.append('edit_bill')
        if request.user.has_perm('invoices.delete_invoice'):
            fields.append('delete_bill')
        return fields

    def url(self,obj):
        if obj.source == 'api':
            return reverse('invoices-pdf', kwargs={'pk': obj.pk})
        if obj.id:
            return reverse('invoices:index_id', kwargs={"id": obj.id})
        else:
            return reverse('invoices:index_id_csid', kwargs={"id": 0, "cs_id":obj.issued_for.id})

    def Invoice(self, obj):
        return format_html('<a class="btn btn-sm btn-outline-secondary" href="{}">{}</a>', self.url(obj), _('View'))

    @admin.display(description=_('Edit bill'), empty_value='')
    def edit_bill(self, obj):
        if not obj.pk:
            return ''
        if is_legacy_invoice_draft(obj):
            return format_html('<a class="btn btn-sm btn-outline-primary" href="{}">{}</a>', self.url(obj), _('Edit'))
        if obj.source == 'api':
            return _('Desktop invoice')
        if obj.is_posted:
            if self.allow_unpost and can_unpost_legacy_invoice(obj):
                url = reverse('admin:invoices_invoice_unpost', args=[obj.pk])
                return format_html('<a class="btn btn-sm btn-outline-warning" href="{}">{}</a>', url, _('Unpost'))
            return _('Posted bill')
        return obj.get_status_display().capitalize()

    @admin.display(description=_('Delete bill'), empty_value='')
    def delete_bill(self, obj):
        if obj.pk and is_legacy_invoice_draft(obj):
            url = reverse('admin:invoices_invoice_delete', args=[obj.pk])
            return format_html('<a class="btn btn-sm btn-outline-danger" href="{}">{}</a>', url, _('Delete'))
        return ''

    def get_form(self, request, obj=None, **kwargs):
        form = super(InvoiceInline, self).get_form(request, obj, **kwargs)
        form.base_fields['user'] = request.user
        return form

    def nep_date(self, obj):
        try:
            # valid_dob = (self.date.split('-'))
            # return NepaliDate.to_nepali_date(obj.date)
            return NepDate.date.from_datetime_date(obj.date)
        except:
            return '-'
        return

    is_vat = False

    def get_queryset(self, request):
        return super().get_queryset(request).filter(is_vat=self.is_vat)


class VatInline(InvoiceInline):
    verbose_name = "VAT"
    verbose_name_plural = "VAT Invoices"
    fields = ('Invoice','nep_date','is_posted', 'total','to_pay', 'tax', 'vat_bill_no')
    readonly_fields = InvoiceInline.readonly_fields + ['tax', 'vat_bill_no']

    is_vat = True


class OpeningInline(CustomerHistoryInline):
    model = apps.get_model('invoices', model_name='OpeningBalance')
    verbose_name_plural = _('Opening balances')
    # fields = '__all__'
    extra = 0
    classes = ["tab-opening-inline", "collapse"]
    show_change_link = True



class InvoiceNumInline(admin.TabularInline):
    model = apps.get_model('invoices', model_name='InvNum')
    extra = 0
    show_change_link = False


class UnpostInvoiceForm(forms.Form):
    unpost_pin = UnpostPinField()
    reason = forms.CharField(label=_('Reason'), max_length=500, widget=forms.Textarea(attrs={'rows': 3}))
    stock_choice = forms.ChoiceField(
        label="Warehouse stock", choices=[("return", "Return items with warehouse codes"), ("keep", "Keep deductions")],
        widget=forms.RadioSelect,
    )


@admin.register(apps.get_model('invoices', model_name='Invoice'))
class MyInvoiceAdmin(OwnerScopedAdmin, admin.ModelAdmin):
    delete_confirmation_template = "admin/invoices/invoice/delete_confirmation.html"
    model = apps.get_model('invoices', model_name='Invoice')
    list_display = ('date','issued_for','is_posted', 'to_pay', 'total',)
    readonly_fields = ( 'Bill',)
    inlines=[InvoiceNumInline,]

    def get_urls(self):
        return [
            path(
                '<int:object_id>/unpost/',
                self.admin_site.admin_view(self.unpost_view),
                name='invoices_invoice_unpost',
            ),
        ] + super().get_urls()

    @method_decorator(require_http_methods(['GET', 'POST']))
    def unpost_view(self, request, object_id):
        invoice = get_object_or_404(self.get_queryset(request), pk=object_id)
        if not unpost_profile(request.user, invoice.owner_id):
            raise PermissionDenied("You do not have permission to unpost this bill.")
        customer_url = (
            reverse('admin:invoices_customer_change', args=[invoice.issued_for_id])
            if invoice.issued_for_id
            else reverse('admin:invoices_invoice_changelist')
        )
        if not can_unpost_legacy_invoice(invoice):
            self.message_user(request, _('This bill cannot be unposted.'), messages.ERROR)
            return redirect(customer_url)
        form = UnpostInvoiceForm(request.POST if request.method == 'POST' else None)
        if not returnable_stock(invoice):
            form.fields.pop("stock_choice")
        if request.method == 'POST' and form.is_valid():
            try:
                unpost_legacy_invoice(
                    invoice.pk, request.user, form.cleaned_data['reason'],
                    pin=form.cleaned_data["unpost_pin"],
                    return_items=form.cleaned_data.get("stock_choice") == "return",
                )
            except self.model.DoesNotExist as error:
                raise Http404 from error
            except ValidationError as error:
                form.add_error(None, error.detail[0])
            else:
                self.message_user(request, _('Bill returned to draft.'), messages.SUCCESS)
                return redirect(customer_url)
        return TemplateResponse(request, 'admin/invoices/invoice/unpost.html', {
            **self.admin_site.each_context(request),
            'title': _('Unpost bill'),
            'invoice': invoice,
            'form': form,
            'customer_url': customer_url,
        })

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        if obj and (obj.is_posted or obj.source == 'api'):
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return (
            obj is not None
            and is_legacy_invoice_draft(obj)
            and super().has_delete_permission(request, obj)
        )

    def delete_model(self, request, obj):
        invoice = self.get_queryset(request).select_for_update().filter(pk=obj.pk).first()
        if invoice is None or not self.has_delete_permission(request, invoice):
            raise PermissionDenied
        if returnable_stock(invoice):
            choice = request.POST.get("stock_choice")
            if choice not in ("return", "keep"):
                raise PermissionDenied("Choose how to handle warehouse stock.")
            stock = reconcile(invoice, request.user, [], returning=True) if choice == "return" else {}
            audit(request.user, invoice, "legacy_delete", {"stock_choice": choice, **stock})
        request.deleted_invoice_customer_id = invoice.issued_for_id
        super().delete_model(request, invoice)

    def delete_view(self, request, object_id, extra_context=None):
        invoice = get_object_or_404(self.get_queryset(request), pk=object_id)
        return super().delete_view(request, object_id, {
            **(extra_context or {}), "has_stock": bool(returnable_stock(invoice)),
        })

    def response_delete(self, request, obj_display, obj_id):
        response = super().response_delete(request, obj_display, obj_id)
        customer_id = request.deleted_invoice_customer_id
        if customer_id and request.user.has_perm('invoices.view_customer'):
            return redirect('admin:invoices_customer_change', customer_id)
        return response

    def Bill(self, obj):
        return mark_safe("<a href=\"%s\"> View </a>" % self.url(obj) )

    def url(self,obj):
        if obj.source == 'api':
            return reverse('invoices-pdf', kwargs={'pk': obj.pk})
        if obj.id:
            return reverse('invoices:index_id', kwargs={"id": obj.id})
        else:
            return reverse('invoices:index_id_csid', kwargs={"id": 0, "cs_id":obj.issued_for.id})

    # def get_queryset(self, request):
    #     qs = super().get_queryset(request).order_by('-date')
    #     return qs[:100]


class CustomerTypeFilter(admin.SimpleListFilter):
    title = _("Customer type")
    parameter_name = "customer_type"

    def lookups(self, request, model_admin):
        return [*model_admin.model.Type.choices, ("all", _("All customers"))]

    def choices(self, changelist):
        selected = self.value() or "company"
        for value, label in self.lookup_choices:
            yield {
                "selected": value == selected,
                "query_string": changelist.get_query_string({self.parameter_name: value}),
                "display": label,
            }

    def queryset(self, request, queryset):
        if self.value() == "all":
            return queryset
        return queryset.filter(customer_type=self.value() or "company")


@admin.register(apps.get_model('invoices', model_name='Customer'))
class CustomerAdmin(admin.ModelAdmin):
    model = apps.get_model('invoices', model_name='Customer')
    ordering = ('name',)
    list_filter = (CustomerTypeFilter,)
    list_display = ['name', 'phone', 'pan', 'address', 'total_due', 'outstanding_balance']
    inlines = [InvoiceInline, VatInline, PaymentInline, OpeningInline]
    readonly_fields = ('outstanding_balance', 'addInvoice')
    search_fields = ('name','address', 'phone','pan')
    classes = ('extrapretty',)
    admin_order_field = ('remaining_pay',)
    fieldsets = (
        (_("Customer"),
            { "fields": ('name', 'customer_type', 'outstanding_balance', 'addInvoice'),
            "classes": ["tab-basic",],}
        ),
        ("Other Details",
            {
            'classes': ('collapse', "other"),
            "fields": ("contact_person", "phone", "pan", "address", )
            }
        )
    )
    save_on_top = True
    tabs = [
        ("Payment", ["tab-payment-inline",]),
        ("Invoices", ["tab-invoice-inline",]),
        ("Opening", ["tab-opening-inline",]),
        ("Basic Info", ["tab-basic", "other"])
    ]


    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            billing_owner_id=models.Value(owner_id_for(request), output_field=models.IntegerField())
        )

    def save_formset(self, request, form, formset, change):
        if formset.model in (Payment, OpeningBalance):
            for row in formset.forms:
                if row.has_changed() and not row.instance.pk:
                    row.instance.owner_id = require_owner(request)
        super().save_formset(request, form, formset, change)

    @admin.display(description=_('Total due'))
    def total_due(self, obj):
        if obj.billing_owner_id:
            return obj.remaining_pay(owner_id=obj.billing_owner_id)

    @admin.display(description=_('Outstanding balance'), empty_value='')
    def outstanding_balance(self, obj):
        if obj and obj.pk and obj.billing_owner_id:
            return 'NPR {:,.2f}'.format(obj.arthik_remaining_pay(owner_id=obj.billing_owner_id))
        return ''

    @admin.display(description=_('New invoice'))
    def addInvoice(self, obj):
        if not obj or not obj.pk:
            return _('Save the customer first')
        if not obj.billing_owner_id:
            return _('Assign a company to create invoices.')
        url = reverse('invoices:index_id_csid', kwargs={'id': 0, 'cs_id': obj.pk})
        return format_html('<a class="btn btn-sm btn-primary" href="{}">{}</a>', url, _('Add New Invoice'))


# Register your models here.
from .models import *
from django.apps import apps
from operations.stock.models import StockPolicy


class InvoiceAccountInline(admin.TabularInline):
    model = InvoiceAccount
    extra = 0

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "bank":
            kwargs["queryset"] = InvoiceAccount.objects.filter(
                owner_id=request.resolver_match.kwargs.get("object_id"), kind=InvoiceAccount.Kind.BANK
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class StockPolicyInline(admin.TabularInline):
    model = StockPolicy
    extra = 0
    template = "admin/invoices/owner/stock_policies.html"
    verbose_name = "Stock policy"
    verbose_name_plural = "Stock policies"

    def get_formset(self, request, obj=None, **kwargs):
        kwargs["help_texts"] = {
            "role": "A Django group assigned to users under Users → Groups.",
            "policy": "What happens when Save & Print would leave a warehouse section with negative stock.",
        }
        return super().get_formset(request, obj, **kwargs)


class OwnerForm(forms.ModelForm):
    unpost_pin = UnpostPinField(
        required=False, help_text="Enter 4 to 8 digits. Leave blank to keep the current PIN."
    )

    def save(self, commit=True):
        if self.cleaned_data.get("unpost_pin"):
            self.instance.set_unpost_pin(self.cleaned_data["unpost_pin"])
        return super().save(commit=commit)


@admin.register(Owner)
class CompanyAdmin(admin.ModelAdmin):
    form = OwnerForm
    list_display = ("name", "invoice_layout")
    inlines = [InvoiceAccountInline, StockPolicyInline]

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def get_inlines(self, request, obj):
        return self.inlines if request.user.is_superuser else []

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset if request.user.is_superuser else for_owner(queryset, request, "pk")


admin.site.unregister(User)

class UserTypeInline( admin.StackedInline ):
    model = apps.get_model('invoices', model_name="UserSystem")

    def get_exclude(self, request, obj=None):
        if not request.user.is_superuser:
            return ("invoice_unpost",)
        return super().get_exclude(request, obj)

class UserAdmin(BaseUserAdmin):
    inlines=(UserTypeInline, )
    extra = 1

admin.site.register(User, UserAdmin)

for x in apps.get_models():
    # if 'User' in str(x):
    #     continue
    # if 'viewflow' in str(x):
    #     admin.site.unregister(x)


        for r in allowed_list:
            if x._meta.app_label == 'invoices' and r == x.__name__:
                try:
                    admin.site.register(x)
                except:
                    pass



@admin.register(apps.get_model('invoices', model_name='Term'))
class TermAdmin(admin.ModelAdmin):
    list_display = ['title','start_date', 'end_date', 'total_due', 'total_sales', 'see_monthly_details', 'see_monthly_vat_details' ]
    readonly_fields = ('total_due', 'total_sales', 'see_monthly_details', 'total_vat_sales', 'see_monthly_vat_details')

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            billing_owner_id=models.Value(owner_id_for(request), output_field=models.IntegerField())
        )

    def total_due(self, obj):
        if not obj.billing_owner_id:
            return ''
        from operations.services import total
        opening = total(OpeningBalance.objects.filter(owner_id=obj.billing_owner_id, term=obj), 'amount')
        sales = total(Invoice.objects.filter(owner_id=obj.billing_owner_id, status='posted', date__range=(obj.start_date, obj.end_date)), 'to_pay')
        payments = total(Payment.objects.filter(owner_id=obj.billing_owner_id).filter(Q(date__range=(obj.start_date, obj.end_date), term__isnull=True) | Q(term=obj)), 'amount')
        total_due_amount = opening + sales - payments
        return "NPR {:,.2f}".format(total_due_amount)

    def total_sales(self, obj):
        if not obj.billing_owner_id:
            return ''
        balances = Invoice.objects.filter(owner_id=obj.billing_owner_id, status='posted').filter(Q(date__gte=obj.start_date) & Q(date__lte = obj.end_date) & Q(is_vat=False))
        total_sales_amount = 0
        for x in balances:
            total_sales_amount += x.total
        return "NPR {:,.2f}".format(total_sales_amount)

    def total_vat_sales(self, obj):
        if not obj.billing_owner_id:
            return ''
        balances = Invoice.objects.filter(owner_id=obj.billing_owner_id, status='posted').filter(Q(date__gte=obj.start_date) & Q(date__lte = obj.end_date) & Q(is_vat=True))
        total_sales_amount = 0
        for x in balances:
            total_sales_amount += x.total
        return "NPR {:,.2f}".format(total_sales_amount)

    def see_monthly_details(self,obj):
        try:
            return format_html("<a href='%s' target='_blank' class='button'>Open Monthly Statement</a>" % reverse('invoices:term_monthly_details', kwargs= {"term": obj.id}))
        except:
            return None

    def see_monthly_vat_details(self,obj):
        try:
            return format_html("<a href='%s' target='_blank' class='button'>Open Monthly VAT Statement</a>" % reverse('invoices:vat_term_monthly_details', kwargs= {"term": obj.id, "vat":1}))
        except:
            return None



@admin.register(apps.get_model('invoices', model_name='OpeningBalance'))
class OpeningAdmin(OwnerScopedAdmin, admin.ModelAdmin):
    list_display = ['customer', 'closing_due', 'term']

    def save_model(self, request, obj, form, change):
        if not change:
            obj.owner_id = require_owner(request)
        super().save_model(request, obj, form, change)
    readonly_fields = [ 'closing_due', 'term_start', 'term_end', 'print_statement','print_vat_statement', 'term', 'print_monthly_statement',  'print_monthly_vat_statement']
    list_filter = ['customer', 'term']
    search_fields = ('customer__name',)


    def print_statement(self,obj):
        return format_html("<a href='%s' target='_blank' class='button'>Open Statement</a>" % reverse('invoices:customer_term', kwargs= {"id":obj.id}))

    def print_vat_statement(self,obj):
        return format_html("<a href='%s' target='_blank' class='button'>Open Statement</a>" % reverse('invoices:vat_customer_term', kwargs= {"id":obj.id, "vat":1}))

    def print_monthly_statement(self, obj):
        return format_html("<a href='%s' target='_blank' class='button'>Open Monthly Statement</a>" % reverse('invoices:term_details', kwargs= {"id":obj.customer.id, "term": obj.term.id}))

    def print_monthly_vat_statement(self, obj):
        return format_html("<a href='%s' target='_blank' class='button'>Open Monthly Statement</a>" % reverse('invoices:vat_term_details', kwargs= {"id":obj.customer.id, "term": obj.term.id, "vat":1}))
