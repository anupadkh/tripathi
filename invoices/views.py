from decimal import Decimal
from html import unescape
from uuid import uuid4

from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpResponseBadRequest, HttpResponseForbidden, JsonResponse
from django.db.models import Q, OuterRef, Subquery
from django.utils.dateparse import parse_date
from operations.stock.billing import ShortageWarning
from operations.stock.models import ItemType, Section, ItemRate
from operations.models import StockBalance
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import strip_tags
from django.views.decorators.http import require_safe
from rest_framework.exceptions import ValidationError
import nepali_datetime
from .models import *
from .services import save_legacy_invoice, can_unpost_legacy_invoice, unpost_profile
from .ownership import for_owner, require_owner
import json
# from nepali_date import NepaliDate
import nepali_datetime as NepDate
import pandas as pd

"""
inv_no = Invoice Counter
invoice_no = Invoice Number
"""
def sanitize_floats(x):
    if type(x) == str:
        return float(x)
    else:
        return x


def has_invoice_notes(notes):
    return unescape(strip_tags(notes or '')).strip() not in ('', '1.')


@login_required
@require_safe
def catalogue(request):
    if not any(request.user.has_perm(f"invoices.{action}_invoice") for action in ("add", "change")):
        return HttpResponseForbidden()
    owner_id = require_owner(request)
    try:
        day = parse_date(request.GET.get("date", ""))
    except ValueError:
        day = None
    if not day:
        return HttpResponseBadRequest("Choose an invoice date.")
    items = ItemType.objects.filter(owner_id=owner_id, item__active=True).select_related("owner")
    if "code" in request.GET:
        items = items.filter(code=request.GET["code"].strip())
    elif request.GET.get("q"):
        search = request.GET["q"].strip()
        items = items.filter(
            Q(code__icontains=search) | Q(meta_json__name__icontains=search)
            | Q(meta_json__description__icontains=search) | Q(item__name__icontains=search)
        )
    rates = ItemRate.objects.filter(
        item_type_id=OuterRef("pk"), effective_from_date__lte=day
    ).order_by("-effective_from_date")
    items = items.annotate(
        price=Subquery(rates.values("rate")[:1]),
        effective=Subquery(rates.values("effective_from_date")[:1]),
        rate_note=Subquery(rates.values("description")[:1]),
    ).order_by("code")[:100]
    results = [
        {"code": item.code, "item_id": item.item_id, "meta_json": item.invoice_details(),
         "price": item.price, "effective": item.effective, "rate_note": item.rate_note}
        for item in items
    ]
    balances = StockBalance.objects.filter(
        item_id__in=[item["item_id"] for item in results],
        location__section__warehouse__owner_id=owner_id,
    ).values_list("item_id", "location__section__pk", "quantity")
    available = {}
    for item_id, section_id, quantity in balances:
        available.setdefault(item_id, {})[section_id] = quantity
    for item in results:
        item["available"] = available.get(item.pop("item_id"), {})
    return JsonResponse({"items": results})


@login_required
def index(request, id=None, cs_id=None):
    if id == 0 and cs_id:
        if not request.user.has_perm('invoices.add_invoice'):
            return HttpResponseForbidden('Invoice creation permission is required.')
        customer = Customer.objects.get(pk=cs_id)
        invoice = Invoice(issued_for=customer, owner_id=require_owner(request))
        invoice.layout = invoice.owner.invoice_layout
    elif id:
        invoice = get_object_or_404(for_owner(Invoice.objects.select_related('issued_for'), request), pk=id)
        customer = invoice.issued_for
        if not request.user.has_perm('invoices.view_invoice'):
            return HttpResponseForbidden('Invoice viewing permission is required.')
    else:
        return HttpResponseBadRequest('Choose a customer or an invoice from the admin.')
    if invoice.source == 'api':
        return HttpResponseForbidden('Use the desktop/API to view this invoice; the legacy form uses different quantity calculations.')
    write_permission = 'invoices.change_invoice' if invoice.pk else 'invoices.add_invoice'
    can_write = request.user.has_perm(write_permission)
    user_system = UserSystem.objects.filter(user=request.user).first()
    year = invoice.fiscal_year or (user_system.billing_term if user_system else None)
    if request.method == 'POST':
        if not can_write:
            return HttpResponseForbidden('Invoice write permission is required.')
        try:
            details = json.loads(request.POST['invoice'])
            if request.POST.get("shortage_confirmation"):
                details["shortage_confirmation"] = request.POST["shortage_confirmation"]
            invoice = save_legacy_invoice(invoice, year, request.user, json.loads(request.POST['items']), details)
        except ShortageWarning as warning:
            return render(request, "invoice/shortage.html", {
                "warning": warning, "items": request.POST["items"], "details": request.POST["invoice"],
            }, status=409)
        except (ValidationError, ValueError, KeyError) as error:
            return HttpResponseBadRequest(str(error))
        if request.user.has_perm('invoices.view_invoice'):
            return redirect(reverse('invoices:grouped_bill', args=[invoice.pk]) + '?print=1')
    invnum = InvNum.objects.filter(invoice=invoice).first() if invoice.pk else None
    context = {
        'inv_no': invnum.num if invnum else 'Draft', 'id': invoice.pk or 0,
        'invoice': invoice, 'user': request.user, 'owner': invoice.owner,
        'items': invoice.items_set.all() if invoice.pk else [], 'customer': customer,
        'unsaved': can_write and not invoice.is_posted,
        'can_unpost': can_unpost_legacy_invoice(invoice) and bool(unpost_profile(request.user, invoice.owner_id)),
        'has_invoice_notes': has_invoice_notes(invoice.notes),
        'due': customer.arthik_remaining_pay(end_date=invoice.date, owner_id=invoice.owner_id),
    }
    subtotal = sum((item.price or 0 for item in context["items"]), Decimal("0"))
    taxable = sum((item.price or 0 for item in context["items"] if item.taxable), Decimal("0"))
    context["subtotal"] = subtotal
    context["taxable_amount"] = taxable - (
        (invoice.discount or 0) * taxable / subtotal if subtotal else 0
    )
    bill_date = invoice.date or timezone.localdate()
    context['bill_date_ad'] = bill_date.isoformat()
    context['bill_date_bs'] = NepDate.date.from_datetime_date(bill_date).isoformat()
    if context["unsaved"]:
        context["request_id"] = uuid4()
        context["sections"] = Section.objects.filter(
            warehouse__owner=invoice.owner
        ).select_related("warehouse__owner")
        context["default_section"] = user_system.default_warehouse.default_section
        context["allocations"] = {
            str(item.pk): list(item.stock_allocations.values("section", "quantity"))
            for item in context["items"]
        }
        context["metadata"] = {str(item.pk): item.meta_description for item in context["items"]}
    return render(request, 'invoice/index.html', context)


def grouped_bill_lines(items):
    groups = {}
    for position, item in enumerate(items):
        density = (item.density or '').strip().upper()
        if density and item.rate and item.invoice.layout == "foam" and not item.warehouse_code:
            key = (density, item.rate, item.taxable, item.taxable and item.tax_include)
        else:
            key = position
        groups.setdefault(key, []).append(item)

    for entries in groups.values():
        qty = sum(item.qty or 0 for item in entries)
        # Keep individual lines if their net quantity cannot express the charge.
        if len(entries) == 1 or (qty == 0 and any(item.price for item in entries)):
            for item in entries:
                price = item.price or 0
                yield {
                    'density': item.density,
                    'base_rate': item.rate or None,
                    'description': item.description,
                    'item': item,
                    'qty': item.qty,
                    'rate': price / item.qty if item.qty else item.calculated_rate,
                    'price': price,
                    'taxable': item.taxable,
                }
        else:
            first = entries[0]
            price = sum(item.price or 0 for item in entries)
            rate = price / qty if qty else 0
            yield {
                'density': first.density.strip().upper(),
                'base_rate': first.rate,
                'qty': qty,
                'mm': sum((item.mm or 0) * float(item.qty or 0) for item in entries),
                'details': entries,
                'rate': rate,
                'price': price,
                'taxable': first.taxable,
            }


@login_required(login_url='admin:login')
@permission_required('invoices.view_invoice', raise_exception=True)
@require_safe
def grouped_bill(request, id):
    invoice = get_object_or_404(for_owner(Invoice.objects.select_related('issued_for'), request), pk=id)
    if invoice.source == 'api':
        return redirect('invoices-pdf', pk=invoice.pk)
    owner = invoice.owner
    invoice_number = InvNum.objects.filter(invoice=invoice).values_list('num', flat=True).first()
    lines = list(grouped_bill_lines(invoice.items_set.order_by('pk')))
    taxable_amount = (
        invoice.tax / Decimal("0.13") if invoice.tax is not None
        else sum(line['price'] for line in lines if line['taxable']) - (invoice.discount or 0)
    )
    return render(request, 'invoice/grouped/index.html', {
        'invoice': invoice,
        'invoice_number': invoice_number if invoice_number is not None else invoice.pk,
        'customer': invoice.issued_for,
        'owner': owner,
        'bill_date_bs': NepDate.date.from_datetime_date(invoice.date).isoformat() if invoice.date else '',
        'lines': lines,
        'subtotal': sum(line['price'] for line in lines),
        'taxable_amount': taxable_amount,
        'has_invoice_notes': has_invoice_notes(invoice.notes),
        'auto_print': request.GET.get('print') == '1',
    })


@login_required
@permission_required(('invoices.view_invoice','invoices.view_payment','invoices.view_openingbalance'),raise_exception=True)
def customer_details(request,id, vat=False):
    openBal = get_object_or_404(for_owner(OpeningBalance.objects.all(), request), pk=id)


    context = {
        "title": "%s-%s" %(openBal.customer.name , openBal.term.title),
        "invoices": openBal.invoices().filter(is_vat=vat),
        "payments": openBal.payments,
        "opening": openBal,
        "vat": vat
    }
    if vat:
        context['payments'] = []
        openBal.amount = 0
    else:
        context['invoices'] = openBal.invoices()
    return render (request, 'invoice/customer_details.html', context=context)


@login_required
@permission_required(('invoices.view_invoice','invoices.view_payment','invoices.view_openingbalance'),raise_exception=True)
def monthly_details(request, id, term, vat=False):
    customer = Customer.objects.get(id =id)
    opening = get_object_or_404(for_owner(OpeningBalance.objects.all(), request), term_id=term, customer=customer)
    nep_start = NepDate.date.from_datetime_date(opening.term.start_date)
    nep_end = NepDate.date.from_datetime_date(opening.term.end_date)
    if NepDate.date.today()< nep_end:
        nep_end = NepDate.date.today()
    all_calendar = pd.read_csv(nepali_datetime.calendar_file.name, index_col = 0)

    current_year = int(nep_start.year)
    current_month = int(nep_start.month)
    i = True
    titles = []
    openings = []
    sales = []
    payments = []
    id_tags = []
    opening_dates = []

    while (i):
        if current_month == 1:
            prev_month = 12
            prev_year = current_year - 1
        else:
            prev_month = current_month - 1
            prev_year = current_year


        year_calendar = all_calendar.loc[current_year]
        titles.append('%s:%s' % (current_year, year_calendar.index[current_month-1]))
        month_days = int(year_calendar.iloc[current_month - 1])
        prev_month_days = int(all_calendar.loc[prev_year].iloc[prev_month - 1])

        start_day = NepDate.date(prev_year, prev_month, prev_month_days).to_datetime_date()
        end_day = NepDate.date(current_year, current_month, month_days).to_datetime_date()
        opening_dates.append(start_day)
        monthly_opening = opening.amount + sum(opening.sales_until(start_day)) - sum(opening.payments_until(start_day))
        monthly_invoices = customer.posted_invoices(opening.owner_id).filter(
            Q(date__gte = start_day) & Q(date__lte = end_day) & Q(issued_for=customer)
        )
        if vat:
            monthly_invoices = monthly_invoices.filter(is_vat=vat)
        monthly_payments = Payment.objects.filter(owner_id=opening.owner_id).filter(
            Q(date__gte=start_day) & Q(date__lte=end_day) & Q(Q(term__isnull=True) | Q(term__id=term)) & Q(customer=customer)
        )

        i, current_month, current_year = update_loop(i, current_month, current_year, nep_end)
        sales.append(monthly_invoices)
        if vat:
            payments.append([])
            openings.append(0)
        else:
            payments.append(monthly_payments)
            openings.append(monthly_opening)
        id_tags.append('%s%s'%(current_year, current_month))

    context = {
        'page_title': customer.name,
        'titles':titles, 'openings': openings, 'sales': sales, 'debits':payments, 'ids': id_tags,
        # 'titles_ids': zip(titles, id_tags),
        'accounts': zip(id_tags, openings, opening_dates, sales, payments, titles),
        "vat": vat
    }
    return render(request, 'invoice/monthly_details.html', context=context)


def update_loop(i, current_month, current_year, nep_end):
    if (current_year == nep_end.year) & (current_month == nep_end.month):
        i = False
    if current_month == 12:
        current_month = 1
        current_year += 1
    else:
        current_month += 1
    return i, current_month, current_year


@login_required
@permission_required(('invoices.view_invoice','invoices.view_payment','invoices.view_openingbalance'),raise_exception=True)
def term_monthly_details(request, term, vat=False):
    owner_id = require_owner(request)
    opening_bals = OpeningBalance.objects.filter(owner_id=owner_id, term_id=term)
    opening_term = Term.objects.get(id=term)
    monthly_opening = sum(opening_bals.values_list('amount', flat=True))
    nep_start = NepDate.date.from_datetime_date(opening_term.start_date)
    nep_end = NepDate.date.from_datetime_date(opening_term.end_date)
    if NepDate.date.today()< nep_end:
        nep_end = NepDate.date.today()
    all_calendar = pd.read_csv(nepali_datetime.calendar_file.name, index_col = 0)

    current_year = int(nep_start.year)
    current_month = int(nep_start.month)
    i = True
    titles = []
    openings = []
    sales = []
    payments = []
    id_tags = []
    opening_dates = []
    cash_payments = []

    while (i):
        year_calendar = all_calendar.loc[current_year]
        titles.append('%s:%s' % (current_year, year_calendar.index[current_month-1]))
        month_days = int(year_calendar.iloc[current_month - 1])

        start_day = NepDate.date(current_year, current_month, 1).to_datetime_date()
        end_day = NepDate.date(current_year, current_month, month_days).to_datetime_date()
        opening_dates.append(start_day)
        monthly_invoices = Invoice.objects.filter(owner_id=owner_id, status='posted').filter(
            Q(date__gte = start_day) & Q(date__lte = end_day)
        ).prefetch_related('issued_for')
        monthly_payments = Payment.objects.filter(owner_id=owner_id).filter(
            Q(date__gte=start_day) & Q(date__lte=end_day) & Q(Q(term__isnull=True) | Q(term__id=term))
        ).prefetch_related('customer')

        i, current_month, current_year = update_loop(i, current_month, current_year, nep_end)
        if vat:
            monthly_invoices = monthly_invoices.filter(is_vat=vat)
            payments.append([])
            monthly_opening = 0
            openings.append(0)
        else:
            payments.append(monthly_payments)
            openings.append(monthly_opening)
            monthly_opening += sum(monthly_invoices.values_list('total', flat=True)) - sum(monthly_payments.values_list('amount', flat=True)) - sum(monthly_invoices.values_list('paid_amount', flat=True))
        sales.append(monthly_invoices)

        id_tags.append('%s%s'%(current_year, current_month))
        cash_payments.append({'amount':sum(monthly_invoices.values_list('paid_amount', flat=True)), 'date': end_day})

    context = {
        'page_title': "Monthly Summary",
        'titles':titles, 'openings': openings, 'sales': sales, 'debits':payments, 'ids': id_tags,
        'titles_ids': zip(titles, id_tags),
        'accounts': zip(id_tags, openings, opening_dates, sales, payments, titles, cash_payments),
        "vat": vat
    }
    return render(request, 'invoice/monthly_details_term.html', context=context)
