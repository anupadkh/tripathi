from django.apps import apps
from django import forms
from django.contrib import admin, messages
from django.utils.html import format_html
from django.urls import path, reverse, resolve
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
from .services import can_unpost_legacy_invoice, unpost_legacy_invoice
# from nepali_date.date import NepaliDate
import nepali_datetime as NepDate


allowed_list = [
    "ContactPerson", "Customer", "Owner", "InvoiceCounter"
    ]

class PaymentInline(admin.TabularInline):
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
        qs = super().get_queryset(request).filter(receipt__isnull=True)
        UserMode = apps.get_model('invoices', model_name='UserSystem')
        profile = UserMode.objects.filter(user=request.user).first()
        if profile is None or profile.default_term == 1:
            return qs
        a,b, object_id = resolve(request.path)
        op_bal = apps.get_model('invoices', model_name='OpeningBalance')
        try:
            op_bal_reqd = op_bal.objects.filter(customer__id = object_id['object_id']).order_by('-term__start_date')[0]
            return qs.filter(date__gte = op_bal_reqd.term.start_date)
        except:
            return qs


@admin.register(apps.get_model('invoices', model_name='Payment'))
class PaymentAdmin(admin.ModelAdmin):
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
        payment = self.model.objects.select_for_update().filter(pk=obj.pk).first()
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


class InvoiceInline(admin.TabularInline):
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
            if can_unpost_legacy_invoice(obj):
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

    def get_queryset(self, request):
        qs = super(InvoiceInline, self).get_queryset(request).filter(is_vat=False)
        UserMode = apps.get_model('invoices', model_name='UserSystem')
        profile = UserMode.objects.filter(user=request.user).first()
        if profile is None or profile.default_term == 1:
            return qs
        a,b, object_id = resolve(request.path)
        op_bal = apps.get_model('invoices', model_name='OpeningBalance')
        try:
            op_bal_reqd = op_bal.objects.filter(customer__id = object_id['object_id']).order_by('-term__start_date')[0]
            return qs.filter(date__gte = op_bal_reqd.term.start_date)
        except:
            return qs


    # def view(self, request, obj, parent_obj=None):
    #     url = "/hello"
    #     return redirect(url)
    # view.short_description = "Generate Items"


class VatInline(InvoiceInline):
    verbose_name = "VAT"
    verbose_name_plural = "VAT Invoices"
    fields = ('Invoice','nep_date','is_posted', 'total','to_pay', 'tax', 'vat_bill_no')
    readonly_fields = InvoiceInline.readonly_fields + ['tax', 'vat_bill_no']

    def get_queryset(self, request):
        qs = super(InvoiceInline, self).get_queryset(request)
        qs = qs.filter(is_vat=True)
        UserMode = apps.get_model('invoices', model_name='UserSystem')
        profile = UserMode.objects.filter(user=request.user).first()
        if profile is None or profile.default_term == 1:
            return qs
        a,b, object_id = resolve(request.path)
        op_bal = apps.get_model('invoices', model_name='OpeningBalance')
        try:
            op_bal_reqd = op_bal.objects.filter(customer__id = object_id['object_id']).order_by('-term__start_date')[0]
            return qs.filter(date__gte = op_bal_reqd.term.start_date)
        except:
            return qs


class OpeningInline(admin.TabularInline):
    model = apps.get_model('invoices', model_name='OpeningBalance')
    verbose_name_plural = _('Opening balances')
    # fields = '__all__'
    extra = 0
    classes = ["tab-opening-inline", "collapse"]
    show_change_link = True

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        UserMode = apps.get_model('invoices', model_name='UserSystem')
        profile = UserMode.objects.filter(user=request.user).first()
        if profile is None or profile.default_term == 1:
            return qs
        a,b, object_id = resolve(request.path)
        op_bal = apps.get_model('invoices', model_name='OpeningBalance')
        try:
            op_bal_reqd = op_bal.objects.filter(customer__id = object_id['object_id']).order_by('-term__start_date')[0]
            return qs.filter(id=op_bal_reqd.id)
        except:
            return qs

class InvoiceNumInline(admin.TabularInline):
    model = apps.get_model('invoices', model_name='InvNum')
    extra = 0
    show_change_link = False


class UnpostInvoiceForm(forms.Form):
    reason = forms.CharField(label=_('Reason'), max_length=500, widget=forms.Textarea(attrs={'rows': 3}))


@admin.register(apps.get_model('invoices', model_name='Invoice'))
class MyInvoiceAdmin(admin.ModelAdmin):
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
        if not request.user.has_perms((
            'invoices.view_invoice', 'invoices.change_invoice',
        )):
            raise PermissionDenied
        invoice = get_object_or_404(self.get_queryset(request), pk=object_id)
        customer_url = (
            reverse('admin:invoices_customer_change', args=[invoice.issued_for_id])
            if invoice.issued_for_id
            else reverse('admin:invoices_invoice_changelist')
        )
        if not can_unpost_legacy_invoice(invoice):
            self.message_user(request, _('This bill cannot be unposted.'), messages.ERROR)
            return redirect(customer_url)
        form = UnpostInvoiceForm(request.POST if request.method == 'POST' else None)
        if request.method == 'POST' and form.is_valid():
            try:
                unpost_legacy_invoice(invoice.pk, request.user, form.cleaned_data['reason'])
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
        request.deleted_invoice_customer_id = invoice.issued_for_id
        super().delete_model(request, invoice)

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
    list_display = ['name', 'phone', 'pan', 'address', 'remaining_pay', 'arthik_pending']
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


    @admin.display(description=_('Outstanding balance'), empty_value='')
    def outstanding_balance(self, obj):
        return obj.arthik_pending if obj and obj.pk else ''

    @admin.display(description=_('New invoice'))
    def addInvoice(self, obj):
        if not obj or not obj.pk:
            return _('Save the customer first')
        url = reverse('invoices:index_id_csid', kwargs={'id': 0, 'cs_id': obj.pk})
        return format_html('<a class="btn btn-sm btn-primary" href="{}">{}</a>', url, _('Add New Invoice'))


# Register your models here.
from .models import *
from django.apps import apps
admin.site.unregister(User)

class UserTypeInline( admin.StackedInline ):
    model = apps.get_model('invoices', model_name="UserSystem")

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

    def total_due(self, obj):
        from operations.services import total
        opening = total(OpeningBalance.objects.filter(term=obj), 'amount')
        sales = total(Invoice.objects.filter(status='posted', date__range=(obj.start_date, obj.end_date)), 'to_pay')
        payments = total(Payment.objects.filter(Q(date__range=(obj.start_date, obj.end_date), term__isnull=True) | Q(term=obj)), 'amount')
        total_due_amount = opening + sales - payments
        return "NPR {:,.2f}".format(total_due_amount)

    def total_sales(self, obj):
        balances = Invoice.objects.filter(status='posted').filter(Q(date__gte=obj.start_date) & Q(date__lte = obj.end_date) & Q(is_vat=False))
        total_sales_amount = 0
        for x in balances:
            total_sales_amount += x.total
        return "NPR {:,.2f}".format(total_sales_amount)

    def total_vat_sales(self, obj):
        balances = Invoice.objects.filter(status='posted').filter(Q(date__gte=obj.start_date) & Q(date__lte = obj.end_date) & Q(is_vat=True))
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
class OpeningAdmin(admin.ModelAdmin):
    list_display = ['customer', 'closing_due', 'term']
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
