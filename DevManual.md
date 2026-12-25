# Developer manual

This manual describes the current Django implementation. Start with [README.md](README.md) for installation and operator workflows. [RFC.md](RFC.md) records workflow decisions.

## Application structure

| Module | Responsibility |
| --- | --- |
| invoices | Companies, user profiles, customers, historical invoices and payments, browser billing and statements |
| operations | REST API documents, financial and stock ledgers, production, payroll and posting services |
| operations.stock (app label stock) | Company catalogues, warehouses, sections, orders, partial completions and browser stock reconciliation |
| foam_industry | Settings, root URL dispatch and Jazzmin dashboard configuration |

The admin is mounted at /. Browser invoice routes start at /invoice/. REST routes start at /api/v1/. Django admin forms invoke custom ModelAdmin methods for inventory entry, progress, transfer and unpost actions.

## Relationships and ownership

UserSystem.user is a one-to-one extension of Django User. UserSystem.owner selects the company for browser transactions. Owner owns invoice accounts, catalogue item types, warehouses and role-based stock policies. The company's PIN hash authorizes unposting in addition to normal permissions.

Customer records can be shared across companies. Invoice, Payment and OpeningBalance carry explicit owner foreign keys. Items belong to Invoice and inherit its company through that relation. VAT invoices use Invoice.is_vat and vat_bill_no. Term supplies fiscal dates. InvNum attaches one display number to an invoice, while InvoiceCounter tracks a term's numbering.

ItemType links a company code and metadata to the ledger StockItem. ItemRate links dated prices to ItemType. Warehouse contains Sections. Each Section has a one-to-one ledger Location. StockBalance stores an item/location quantity and StockMovement records changes. WarehouseBalance is a proxy over StockBalance used for the admin inventory view.

Stock Order contains OrderLines. Completion records dated quantities and destination sections for those lines. InventoryReversal records the reversal of a movement and optionally its completion. InvoiceAllocation joins invoice lines to coded items and sections. These relationships support partial completion, warehouse deductions and eligible returns.

The operations app also has JobOrder, PurchaseBill and production documents. Follow their API services for their document lifecycle. The stock app's Order/Completion workflow has its own admin entry points.

## Model field reference

The tables below are derived from Django model metadata. They include inherited concrete fields. A relation identifies its target and reverse accessor where supplied. Nullable fields permit database NULL. Blank fields may be omitted during form validation. Decimal fields include precision. Constraints are listed after each model. Serializer and form validation can impose additional requirements.

## invoices models

### invoices.ContactPerson

Source [invoices/models.py](invoices/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| name | CharField | max length 300 |
| phone | IntegerField | nullable; blank |
| address | CharField | nullable; blank; max length 300 |

### invoices.Customer

Source [invoices/models.py](invoices/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| name | CharField | nullable; blank; max length 300 |
| address | CharField | nullable; blank; max length 300 |
| phone | IntegerField | nullable; blank |
| pan | IntegerField | nullable; blank |
| contact_person | ForeignKey | → invoices.ContactPerson; SET_NULL; nullable; blank |
| customer_type | CharField | max length 10; default Customer.Type.COMPANY; choices company = Company, individual = Individual |

### invoices.Invoice

Source [invoices/models.py](invoices/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| owner | ForeignKey | → invoices.Owner; PROTECT; nullable; non-editable |
| layout | CharField | non-editable; max length 16; default 'foam' |
| payment_account | ForeignKey | → invoices.InvoiceAccount; PROTECT; nullable; non-editable |
| payment_reference | CharField | blank; non-editable; max length 100 |
| payment_label | CharField | blank; non-editable; max length 250 |
| issued_for | ForeignKey | → invoices.Customer; PROTECT; nullable; blank |
| issued_by | ForeignKey | → auth.User; SET_NULL; nullable; blank |
| is_posted | BooleanField | default False |
| total | DecimalField | nullable; blank; 18 digits / 2 decimals |
| tax | DecimalField | nullable; blank; 18 digits / 2 decimals |
| paid_amount | DecimalField | nullable; blank; 18 digits / 2 decimals; default 0 |
| date | DateField | nullable; blank |
| to_pay | DecimalField | nullable; blank; 18 digits / 2 decimals; default 0 |
| discount | DecimalField | nullable; blank; 18 digits / 2 decimals; default 0 |
| notes | TextField | nullable; blank |
| vat_bill_no | CharField | nullable; blank; max length 500 |
| is_vat | BooleanField | default False |
| status | CharField | max length 12; default 'draft'; choices draft = draft, grouped = grouped, posted = posted, cancelled = cancelled |
| source | CharField | non-editable; max length 12; default 'legacy' |
| revision | PositiveIntegerField | default 1 |
| fiscal_year | ForeignKey | → invoices.Term; PROTECT; nullable; blank |
| number | CharField | unique; nullable; blank; max length 80 |
| vat_rate | DecimalField | 5 digits / 2 decimals; default Decimal('13.00') |
| cancellation_reason | TextField | blank; default '' |
| credit_bank_name | CharField | blank; max length 100; default '' |

### invoices.Items

Source [invoices/models.py](invoices/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| meta_description | JSONField | blank; default dict |
| warehouse_code | CharField | blank; max length 80 |
| density | CharField | nullable; blank; max length 30 |
| length | FloatField | nullable; blank |
| breadth | FloatField | nullable; blank |
| height | FloatField | nullable; blank |
| mm | FloatField | nullable; blank |
| rate | DecimalField | nullable; blank; 18 digits / 4 decimals |
| description | TextField | nullable; blank |
| calculated_rate | DecimalField | 18 digits / 4 decimals |
| qty | DecimalField | nullable; blank; 18 digits / 4 decimals |
| price | DecimalField | nullable; blank; 18 digits / 2 decimals |
| unit | CharField | max length 20; default 'piece' |
| taxable | BooleanField |  |
| tax_include | BooleanField |  |
| invoice | ForeignKey | → invoices.Invoice; CASCADE |

### invoices.Owner

Source [invoices/models.py](invoices/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| name | CharField | nullable; blank; max length 300 |
| address | CharField | nullable; blank; max length 300 |
| phone | IntegerField | nullable; blank |
| pan | IntegerField | nullable; blank |
| contact_person | ForeignKey | → invoices.ContactPerson; SET_NULL; nullable; blank |
| invoice_layout | CharField | max length 16; default Owner.Layout.FOAM; choices foam = Foam, pe_foam = PE Foam, mattress = Mattress, sofa = Sofa / furniture |
| stock_item_description_field | JSONField | default default_stock_description |
| info | CharField | nullable; blank; max length 100 |
| email | CharField | nullable; blank; max length 254 |
| unpost_pin_hash | CharField | blank; non-editable; max length 128 |

### invoices.InvoiceAccount

Source [invoices/models.py](invoices/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| owner | ForeignKey | → invoices.Owner; reverse invoice_accounts; PROTECT |
| kind | CharField | max length 10; choices cash = Cash, credit = Credit, bank = Bank transfer, qr = Online / QR |
| name | CharField | max length 100 |
| bank | ForeignKey | → invoices.InvoiceAccount; PROTECT; nullable; blank |
| active | BooleanField | default True |

- UniqueConstraint: fields=('owner', 'name') name='unique_owner_invoice_account'

- UniqueConstraint: fields=('owner', 'kind') name='unique_owner_cash_credit' condition=(AND: ('kind__in', ['cash', 'credit']))

### invoices.UserSystem

Source [invoices/models.py](invoices/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| user | OneToOneField | → auth.User; SET_NULL; unique; nullable |
| owner | ForeignKey | → invoices.Owner; SET_NULL; nullable |
| invoice_unpost | CharField | max length 7; default UserSystem.InvoiceUnpost.APPROVE; choices deny = Deny, approve = Approve |
| preferred_warehouse | ForeignKey | → stock.Warehouse; SET_NULL; nullable; blank |
| default_term | IntegerField | default 0; choices 0 = Yes, 1 = No |
| billing_term | ForeignKey | → invoices.Term; SET_NULL; nullable; blank |

### invoices.Payment

Source [invoices/models.py](invoices/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| owner | ForeignKey | → invoices.Owner; PROTECT; nullable; non-editable |
| customer | ForeignKey | → invoices.Customer; PROTECT |
| amount | DecimalField | 18 digits / 2 decimals |
| payment_mode | IntegerField | choices 1 = Cheque, 2 = Cash, 3 = Bank Transfer, 4 = Internet Payment, 5 = Transport, 6 = Bank Deposit, 7 = Goods Returned, 8 = Discount |
| date | DateField | nullable; blank |
| nepali_date | CharField | blank; max length 20; default '' |
| term | ForeignKey | → invoices.Term; SET_NULL; nullable; blank |

### invoices.Term

Source [invoices/models.py](invoices/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| start_date | DateField |  |
| end_date | DateField |  |
| title | CharField | max length 300 |

- CheckConstraint: condition=(AND: ('end_date__gt', F(start_date))) name='check_start_date'

### invoices.OpeningBalance

Source [invoices/models.py](invoices/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| owner | ForeignKey | → invoices.Owner; PROTECT; nullable; non-editable |
| customer | ForeignKey | → invoices.Customer; CASCADE |
| amount | DecimalField | 18 digits / 2 decimals |
| term | ForeignKey | → invoices.Term; CASCADE |

Unique combinations: (('owner', 'customer', 'term'),).

- UniqueConstraint: fields=('customer', 'term') name='unique_unassigned_customer_term' condition=(AND: ('owner__isnull', True))

### invoices.InvoiceCounter

Source [invoices/models.py](invoices/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| term | ForeignKey | → invoices.Term; CASCADE |
| count | IntegerField | default 0 |

- UniqueConstraint: fields=('term',) name='unique_invoice_counter_term'

### invoices.InvNum

Source [invoices/models.py](invoices/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| invoice | OneToOneField | → invoices.Invoice; CASCADE; unique |
| num | IntegerField | default 0 |

## stock models

### stock.Warehouse

Source [operations/stock/models.py](operations/stock/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| owner | ForeignKey | → invoices.Owner; reverse warehouses; PROTECT |
| name | CharField | max length 100 |
| location | CharField | blank; max length 200 |
| code | CharField | max length 32 |

- UniqueConstraint: fields=('owner', 'code') name='stock_owner_warehouse_code'

### stock.Section

Source [operations/stock/models.py](operations/stock/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| warehouse | ForeignKey | → stock.Warehouse; reverse sections; PROTECT |
| name | CharField | max length 80 |
| is_default | BooleanField | non-editable; default False |
| ledger_location | OneToOneField | → operations.Location; PROTECT; unique; non-editable |

- UniqueConstraint: fields=('warehouse', 'name') name='stock_warehouse_section_name'

- UniqueConstraint: fields=('warehouse',) name='stock_one_default_section' condition=(AND: ('is_default', True))

### stock.ItemType

Source [operations/stock/models.py](operations/stock/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| owner | ForeignKey | → invoices.Owner; reverse item_types; PROTECT |
| code | CharField | max length 80 |
| item | ForeignKey | → operations.StockItem; PROTECT |
| meta_json | JSONField | default dict |

- UniqueConstraint: fields=('owner', 'code') name='stock_owner_item_code'

### stock.ItemRate

Source [operations/stock/models.py](operations/stock/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| item_type | ForeignKey | → stock.ItemType; reverse rates; PROTECT |
| effective_from_date | DateField |  |
| rate | FloatField |  |
| description | CharField | blank; max length 250 |

- UniqueConstraint: fields=('item_type', 'effective_from_date') name='stock_item_rate_date'

### stock.StockPolicy

Source [operations/stock/models.py](operations/stock/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| owner | ForeignKey | → invoices.Owner; reverse stock_policies; CASCADE |
| role | ForeignKey | → auth.Group; CASCADE |
| policy | CharField | max length 6; choices stop = Stop, warn = Warn, ignore = Ignore |

- UniqueConstraint: fields=('owner', 'role') name='stock_owner_role_policy'

### stock.InvoiceAllocation

Source [operations/stock/models.py](operations/stock/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| line | ForeignKey | → invoices.Items; reverse stock_allocations; CASCADE |
| item_type | ForeignKey | → stock.ItemType; PROTECT |
| section | ForeignKey | → stock.Section; PROTECT |
| quantity | DecimalField | 18 digits / 4 decimals |

- UniqueConstraint: fields=('line', 'section') name='stock_invoice_line_section'

- CheckConstraint: condition=(AND: ('quantity__gt', 0)) name='stock_invoice_quantity_positive'

### stock.WarehouseBalance

Source [operations/stock/models.py](operations/stock/models.py). Proxy of operations.StockBalance.

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| item | ForeignKey | → operations.StockItem; PROTECT |
| location | ForeignKey | → operations.Location; PROTECT |
| quantity | DecimalField | 18 digits / 4 decimals; default Decimal('0') |

### stock.Order

Source [operations/stock/models.py](operations/stock/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| owner | ForeignKey | → invoices.Owner; PROTECT |
| kind | CharField | max length 10; choices job = Job Order, purchase = Purchase Order |
| number | CharField | non-editable; max length 64 |
| date | DateField | default localdate |
| supplier | ForeignKey | → invoices.Customer; PROTECT; nullable; blank |
| legacy_supplier | ForeignKey | → operations.Supplier; PROTECT; nullable; blank; non-editable |

- UniqueConstraint: fields=('owner', 'kind', 'number') name='stock_owner_order_number'

### stock.OrderLine

Source [operations/stock/models.py](operations/stock/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| order | ForeignKey | → stock.Order; reverse lines; CASCADE |
| item | ForeignKey | → operations.StockItem; PROTECT |
| quantity | DecimalField | 18 digits / 4 decimals |
| remarks | TextField | blank |

- CheckConstraint: condition=(AND: ('quantity__gt', 0)) name='stock_order_line_positive'

### stock.Completion

Source [operations/stock/models.py](operations/stock/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| line | ForeignKey | → stock.OrderLine; reverse completions; PROTECT |
| section | ForeignKey | → stock.Section; PROTECT |
| date | DateField |  |
| quantity | DecimalField | 18 digits / 4 decimals |
| recorded_by | ForeignKey | → auth.User; PROTECT |
| recorded_at | DateTimeField | blank; non-editable |
| request_id | UUIDField | unique; max length 32 |

- CheckConstraint: condition=(AND: ('quantity__gt', 0)) name='stock_completion_positive'

### stock.InventoryReversal

Source [operations/stock/models.py](operations/stock/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| entry | OneToOneField | → operations.StockMovement; reverse inventory_reversal; PROTECT; unique |
| completion | OneToOneField | → stock.Completion; reverse inventory_reversal; PROTECT; unique; nullable; blank |
| date | DateField | default localdate |
| reason | CharField | max length 500 |
| recorded_by | ForeignKey | → auth.User; PROTECT |
| recorded_at | DateTimeField | blank; non-editable |

## operations models

### operations.AccessToken

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| digest | CharField | unique; max length 64 |
| user | ForeignKey | → auth.User; CASCADE |
| expires_at | DateTimeField |  |
| created_at | DateTimeField | blank; non-editable |

### operations.PostingLock

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | PositiveSmallIntegerField | primary key; non-editable; default 1 |

### operations.AuditEvent

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| actor | ForeignKey | → auth.User; SET_NULL; nullable |
| action | CharField | max length 40 |
| resource | CharField | max length 80 |
| resource_id | PositiveIntegerField |  |
| details | JSONField | default dict |
| created_at | DateTimeField | blank; non-editable |

### operations.IdempotencyRecord

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| user | ForeignKey | → auth.User; CASCADE |
| key | CharField | max length 100 |
| request_hash | CharField | max length 64 |
| response | JSONField | default dict |
| created_at | DateTimeField | blank; non-editable |

- UniqueConstraint: fields=('user', 'key') name='unique_user_retry_key'

### operations.DocumentSequence

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| fiscal_year | ForeignKey | → invoices.Term; PROTECT |
| series | CharField | max length 10 |
| value | PositiveIntegerField | default 0 |

- UniqueConstraint: fields=('fiscal_year', 'series') name='unique_document_series'

### operations.Supplier

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| name | CharField | max length 300 |
| address | CharField | blank; max length 300 |
| phone | CharField | blank; max length 40 |
| pan | CharField | blank; max length 40 |
| opening_balance | DecimalField | 18 digits / 2 decimals; default Decimal('0') |

### operations.PaymentAccount

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| name | CharField | unique; max length 100 |
| kind | CharField | max length 10; choices cash = cash, bank = bank, mobile = mobile |
| bank_name | CharField | blank; max length 100 |
| account_number | CharField | blank; max length 100 |
| opening_balance | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| active | BooleanField | default True |

### operations.AccountMovement

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| account | ForeignKey | → operations.PaymentAccount; reverse movements; PROTECT |
| amount | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| date | DateField |  |
| reference | CharField | max length 100 |
| description | CharField | blank; max length 300 |

- UniqueConstraint: fields=('account', 'reference') name='unique_account_movement'

### operations.DensityGroup

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| invoice | ForeignKey | → invoices.Invoice; reverse density_groups; CASCADE |
| density | CharField | max length 30 |
| unit | CharField | max length 20 |
| taxable | BooleanField | default True |
| quantity | DecimalField | 18 digits / 4 decimals |
| rate | DecimalField | 18 digits / 4 decimals; default Decimal('0') |
| amount | DecimalField | 18 digits / 2 decimals; default Decimal('0') |

- UniqueConstraint: fields=('invoice', 'density', 'unit', 'taxable') name='unique_invoice_density_group'

### operations.StockItem

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| sku | CharField | unique; max length 80 |
| name | CharField | max length 200 |
| kind | CharField | max length 12; choices raw = raw, finished = finished, consumable = consumable |
| density | CharField | blank; max length 30 |
| unit | CharField | max length 20; default 'piece' |
| active | BooleanField | default True |

### operations.Location

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| name | CharField | unique; max length 100 |

### operations.SalesLineStock

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| line | OneToOneField | → invoices.Items; reverse stock_link; CASCADE; unique |
| item | ForeignKey | → operations.StockItem; PROTECT |
| location | ForeignKey | → operations.Location; PROTECT |

### operations.StockBalance

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| item | ForeignKey | → operations.StockItem; PROTECT |
| location | ForeignKey | → operations.Location; PROTECT |
| quantity | DecimalField | 18 digits / 4 decimals; default Decimal('0') |

- UniqueConstraint: fields=('item', 'location') name='unique_stock_balance'

### operations.StockMovement

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| item | ForeignKey | → operations.StockItem; PROTECT |
| location | ForeignKey | → operations.Location; PROTECT |
| quantity | DecimalField | 18 digits / 4 decimals |
| date | DateField |  |
| kind | CharField | max length 30 |
| reference | CharField | max length 100 |

- UniqueConstraint: fields=('item', 'location', 'reference') name='unique_stock_movement'

### operations.CustomerReceipt

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| owner | ForeignKey | → invoices.Owner; PROTECT; nullable; non-editable |
| customer | ForeignKey | → invoices.Customer; PROTECT |
| amount | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| method | CharField | max length 10; choices cash = cash, cheque = cheque, mobile = mobile, bank = bank |
| account | ForeignKey | → operations.PaymentAccount; PROTECT |
| cheque_number | CharField | blank; max length 100 |
| cheque_bank | CharField | blank; max length 100 |
| cheque_status | CharField | max length 10; default 'pending'; choices pending = pending, cleared = cleared, bounced = bounced |
| clearance_date | DateField | nullable; blank |
| legacy_payment | OneToOneField | → invoices.Payment; reverse receipt; PROTECT; unique; nullable; blank |

### operations.PaymentAllocation

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| receipt | ForeignKey | → operations.CustomerReceipt; reverse allocations; PROTECT |
| invoice | ForeignKey | → invoices.Invoice; reverse allocations; PROTECT |
| amount | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| reversed | BooleanField | default False |
| reversal_reason | TextField | blank |

- UniqueConstraint: fields=('receipt', 'invoice') name='unique_receipt_invoice'

### operations.AccountTransfer

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| source_account | ForeignKey | → operations.PaymentAccount; reverse +; PROTECT |
| destination_account | ForeignKey | → operations.PaymentAccount; reverse +; PROTECT |
| amount | DecimalField | 18 digits / 2 decimals; default Decimal('0') |

### operations.PurchaseBill

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| supplier | ForeignKey | → operations.Supplier; PROTECT |
| bill_number | CharField | max length 100 |
| billed_date | DateField |  |
| credit_bank_name | CharField | blank; max length 100 |
| payment_method | CharField | max length 10; choices cash = cash, credit = credit, cheque = cheque, bank = bank, mobile = mobile |
| tax | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| total | DecimalField | 18 digits / 2 decimals; default Decimal('0') |

- UniqueConstraint: fields=('supplier', 'bill_number') name='unique_supplier_bill'

### operations.PurchaseLine

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| bill | ForeignKey | → operations.PurchaseBill; reverse lines; CASCADE |
| item | ForeignKey | → operations.StockItem; PROTECT |
| quantity | DecimalField | 18 digits / 4 decimals |
| rate | DecimalField | 18 digits / 4 decimals |
| amount | DecimalField | 18 digits / 2 decimals; default Decimal('0') |

### operations.GoodsReceipt

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| purchase | ForeignKey | → operations.PurchaseBill; reverse receipts; PROTECT |
| received_date | DateField |  |
| location | ForeignKey | → operations.Location; PROTECT |

### operations.GoodsReceiptLine

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| receipt | ForeignKey | → operations.GoodsReceipt; reverse lines; CASCADE |
| purchase_line | ForeignKey | → operations.PurchaseLine; reverse receipt_lines; PROTECT |
| quantity | DecimalField | 18 digits / 4 decimals |

- UniqueConstraint: fields=('receipt', 'purchase_line') name='unique_receipt_purchase_line'

### operations.SupplierPayment

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| supplier | ForeignKey | → operations.Supplier; PROTECT |
| purchase | ForeignKey | → operations.PurchaseBill; PROTECT; nullable; blank |
| amount | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| method | CharField | max length 10; choices cash = cash, cheque = cheque, mobile = mobile, bank = bank |
| account | ForeignKey | → operations.PaymentAccount; PROTECT |
| cheque_number | CharField | blank; max length 100 |
| cheque_bank | CharField | blank; max length 100 |
| cheque_status | CharField | max length 10; default 'pending'; choices pending = pending, cleared = cleared, bounced = bounced |
| clearance_date | DateField | nullable; blank |

### operations.StockAdjustment

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| location | ForeignKey | → operations.Location; PROTECT |
| reason | CharField | max length 300 |

### operations.StockAdjustmentLine

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| adjustment | ForeignKey | → operations.StockAdjustment; reverse lines; CASCADE |
| item | ForeignKey | → operations.StockItem; PROTECT |
| quantity | DecimalField | 18 digits / 4 decimals |

### operations.JobOrder

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| product | ForeignKey | → operations.StockItem; PROTECT |
| planned_quantity | DecimalField | 18 digits / 4 decimals |
| completed | BooleanField | default False |

### operations.MaterialIssue

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| job | ForeignKey | → operations.JobOrder; reverse issues; PROTECT |
| location | ForeignKey | → operations.Location; PROTECT |

### operations.MaterialIssueLine

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| issue | ForeignKey | → operations.MaterialIssue; reverse lines; CASCADE |
| item | ForeignKey | → operations.StockItem; PROTECT |
| quantity | DecimalField | 18 digits / 4 decimals |

### operations.ProductionReport

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| job | ForeignKey | → operations.JobOrder; reverse reports; PROTECT |
| location | ForeignKey | → operations.Location; PROTECT |
| produced_quantity | DecimalField | 18 digits / 4 decimals |

### operations.ProductionConsumption

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| report | ForeignKey | → operations.ProductionReport; reverse consumption; CASCADE |
| item | ForeignKey | → operations.StockItem; PROTECT |
| consumed_quantity | DecimalField | 18 digits / 4 decimals |
| waste_quantity | DecimalField | 18 digits / 4 decimals; default Decimal('0') |

- UniqueConstraint: fields=('report', 'item') name='unique_report_consumption'

### operations.ExpenseCategory

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| name | CharField | unique; max length 100 |

### operations.Expense

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| category | ForeignKey | → operations.ExpenseCategory; PROTECT |
| payee | CharField | blank; max length 200 |
| origin | CharField | blank; max length 200 |
| amount | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| account | ForeignKey | → operations.PaymentAccount; PROTECT |
| job | ForeignKey | → operations.JobOrder; PROTECT; nullable; blank |
| worksheet | ForeignKey | → operations.Worksheet; PROTECT; nullable; blank |

### operations.Worker

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| name | CharField | max length 200 |
| phone | CharField | blank; max length 40 |
| salary_basis | CharField | max length 10; choices monthly = monthly, daily = daily, hourly = hourly, piece = piece |
| rate | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| overtime_rate | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| active | BooleanField | default True |

### operations.Worksheet

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| job | ForeignKey | → operations.JobOrder; PROTECT; nullable; blank |
| description | TextField |  |

### operations.LabourEntry

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| worksheet | ForeignKey | → operations.Worksheet; reverse entries; PROTECT |
| worker | ForeignKey | → operations.Worker; PROTECT |
| units | DecimalField | 18 digits / 4 decimals |
| overtime_hours | DecimalField | 18 digits / 4 decimals; default Decimal('0') |

- UniqueConstraint: fields=('worksheet', 'worker') name='unique_worksheet_worker'

### operations.PayrollRun

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| start_date | DateField |  |
| end_date | DateField |  |
| expected_days | PositiveIntegerField | default 26 |
| total | DecimalField | 18 digits / 2 decimals; default Decimal('0') |

### operations.PayrollLine

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| run | ForeignKey | → operations.PayrollRun; reverse lines; CASCADE |
| worker | ForeignKey | → operations.Worker; PROTECT |
| units | DecimalField | 18 digits / 4 decimals; default Decimal('0') |
| overtime_hours | DecimalField | 18 digits / 4 decimals; default Decimal('0') |
| base_pay | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| overtime_pay | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| allowances | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| deductions | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| advances | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| net_pay | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| salary_basis | CharField | max length 10 |
| rate | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| overtime_rate | DecimalField | 18 digits / 2 decimals; default Decimal('0') |

- UniqueConstraint: fields=('run', 'worker') name='unique_payroll_worker'

### operations.PayrollAdjustment

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| run | ForeignKey | → operations.PayrollRun; reverse adjustments; CASCADE |
| worker | ForeignKey | → operations.Worker; PROTECT |
| kind | CharField | max length 12; choices allowance = allowance, deduction = deduction |
| amount | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| reason | CharField | max length 300 |

### operations.SalaryAdvance

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| worker | ForeignKey | → operations.Worker; PROTECT |
| amount | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| account | ForeignKey | → operations.PaymentAccount; PROTECT |
| settled_in | ForeignKey | → operations.PayrollRun; PROTECT; nullable; blank |

### operations.SalaryPayment

Source [operations/models.py](operations/models.py).

| Field | Type | Relation / rules |
| --- | --- | --- |
| id | AutoField | primary key; blank |
| date | DateField | default localdate |
| status | CharField | max length 12; default 'draft'; choices draft = draft, posted = posted, cancelled = cancelled |
| revision | PositiveIntegerField | default 1 |
| notes | TextField | blank |
| cancellation_reason | TextField | blank |
| created_by | ForeignKey | → auth.User; SET_NULL; nullable |
| created_at | DateTimeField | blank; non-editable |
| payroll_line | ForeignKey | → operations.PayrollLine; reverse payments; PROTECT |
| amount | DecimalField | 18 digits / 2 decimals; default Decimal('0') |
| account | ForeignKey | → operations.PaymentAccount; PROTECT |

## REST API

Authentication accepts Django sessions or the project's expiring token authentication. Login is POST /api/v1/auth/login/. Logout is POST /api/v1/auth/logout/. Current user information is GET /api/v1/auth/me/. See operations/authentication.py and operations/permissions.py for enforcement.

Use /api/v1/schema/ for the generated OpenAPI schema and /api/v1/docs/ for interactive request and response definitions. Serializer definitions live in operations/serializers.py. The route inventory below is derived from the registered viewsets. Collection paths end in / and detail paths add {id}/. Standard actions depend on the viewset and model permissions. BaseViewSet allows GET, POST, PUT and PATCH. Read-only resources expose list and detail reads.

### /api/v1/customers/

Viewset `CustomerViewSet`.

- GET `/api/v1/customers/{id}/statement/` → `statement`.

### /api/v1/payments/

Viewset `LegacyPaymentViewSet`.


### /api/v1/opening-balances/

Viewset `OpeningBalanceViewSet`.


### /api/v1/suppliers/

Viewset `SupplierViewSet`.

- GET `/api/v1/suppliers/{id}/statement/` → `statement`.

### /api/v1/items/

Viewset `StockItemViewSet`.


### /api/v1/locations/

Viewset `LocationViewSet`.


### /api/v1/bank-accounts/

Viewset `BankAccountViewSet`.

- GET `/api/v1/bank-accounts/{id}/balance/` → `balance`.

### /api/v1/payment-accounts/

Viewset `AccountViewSet`.

- GET `/api/v1/payment-accounts/{id}/balance/` → `balance`.

### /api/v1/account-movements/

Viewset `AccountMovementViewSet`.


### /api/v1/workers/

Viewset `WorkerViewSet`.


### /api/v1/fiscal-years/

Viewset `TermViewSet`.


### /api/v1/invoices/

Viewset `InvoiceViewSet`.

- POST `/api/v1/invoices/{id}/cancel/` → `cancel`.
- POST `/api/v1/invoices/{id}/group/` → `group`.
- PATCH `/api/v1/invoices/{id}/groups/(?P<group_id>[^/.]+)/` → `groups`.
- GET `/api/v1/invoices/{id}/pdf/` → `pdf`.
- POST `/api/v1/invoices/{id}/post/` → `post`.
- POST `/api/v1/invoices/{id}/preview/` → `preview`.

### /api/v1/customer-payments/

Viewset `ReceiptViewSet`.

- POST `/api/v1/customer-payments/{id}/allocate/` → `allocate`.
- POST `/api/v1/customer-payments/{id}/bounce/` → `bounce`.
- POST `/api/v1/customer-payments/{id}/cancel/` → `cancel`.
- POST `/api/v1/customer-payments/{id}/clear/` → `clear`.
- POST `/api/v1/customer-payments/{id}/post/` → `post`.
- POST `/api/v1/customer-payments/{id}/reverse-allocations/` → `reverse_allocations`.

### /api/v1/cheques/

Viewset `ChequeViewSet`.

- POST `/api/v1/cheques/{id}/allocate/` → `allocate`.
- POST `/api/v1/cheques/{id}/bounce/` → `bounce`.
- POST `/api/v1/cheques/{id}/cancel/` → `cancel`.
- POST `/api/v1/cheques/{id}/clear/` → `clear`.
- POST `/api/v1/cheques/{id}/post/` → `post`.
- POST `/api/v1/cheques/{id}/reverse-allocations/` → `reverse_allocations`.

### /api/v1/account-transfers/

Viewset `TransferViewSet`.

- POST `/api/v1/account-transfers/{id}/cancel/` → `cancel`.
- POST `/api/v1/account-transfers/{id}/post/` → `post`.

### /api/v1/purchase-bills/

Viewset `PurchaseViewSet`.

- POST `/api/v1/purchase-bills/{id}/cancel/` → `cancel`.
- POST `/api/v1/purchase-bills/{id}/post/` → `post`.

### /api/v1/goods-receipts/

Viewset `GoodsReceiptViewSet`.

- POST `/api/v1/goods-receipts/{id}/cancel/` → `cancel`.
- POST `/api/v1/goods-receipts/{id}/post/` → `post`.

### /api/v1/supplier-payments/

Viewset `SupplierPaymentViewSet`.

- POST `/api/v1/supplier-payments/{id}/bounce/` → `bounce`.
- POST `/api/v1/supplier-payments/{id}/cancel/` → `cancel`.
- POST `/api/v1/supplier-payments/{id}/clear/` → `clear`.
- POST `/api/v1/supplier-payments/{id}/post/` → `post`.

### /api/v1/stock/balances/

Viewset `BalanceViewSet`.


### /api/v1/stock/movements/

Viewset `MovementViewSet`.


### /api/v1/stock-adjustments/

Viewset `AdjustmentViewSet`.

- POST `/api/v1/stock-adjustments/{id}/cancel/` → `cancel`.
- POST `/api/v1/stock-adjustments/{id}/post/` → `post`.

### /api/v1/job-orders/

Viewset `JobViewSet`.

- POST `/api/v1/job-orders/{id}/cancel/` → `cancel`.
- POST `/api/v1/job-orders/{id}/complete/` → `complete`.
- POST `/api/v1/job-orders/{id}/post/` → `post`.

### /api/v1/material-issues/

Viewset `IssueViewSet`.

- POST `/api/v1/material-issues/{id}/cancel/` → `cancel`.
- POST `/api/v1/material-issues/{id}/post/` → `post`.

### /api/v1/production-reports/

Viewset `ProductionViewSet`.

- POST `/api/v1/production-reports/{id}/cancel/` → `cancel`.
- POST `/api/v1/production-reports/{id}/post/` → `post`.

### /api/v1/expense-categories/

Viewset `CategoryViewSet`.


### /api/v1/expenses/

Viewset `ExpenseViewSet`.

- POST `/api/v1/expenses/{id}/cancel/` → `cancel`.
- POST `/api/v1/expenses/{id}/post/` → `post`.

### /api/v1/worksheets/

Viewset `WorksheetViewSet`.

- POST `/api/v1/worksheets/{id}/cancel/` → `cancel`.
- POST `/api/v1/worksheets/{id}/post/` → `post`.

### /api/v1/labour-entries/

Viewset `LabourViewSet`.


### /api/v1/payroll-runs/

Viewset `PayrollViewSet`.

- POST `/api/v1/payroll-runs/{id}/approve/` → `approve`.
- POST `/api/v1/payroll-runs/{id}/calculate/` → `calculate`.
- POST `/api/v1/payroll-runs/{id}/cancel/` → `cancel`.
- POST `/api/v1/payroll-runs/{id}/post/` → `post`.

### /api/v1/salary-advances/

Viewset `AdvanceViewSet`.

- POST `/api/v1/salary-advances/{id}/cancel/` → `cancel`.
- POST `/api/v1/salary-advances/{id}/post/` → `post`.

### /api/v1/salary-payments/

Viewset `SalaryPaymentViewSet`.

- POST `/api/v1/salary-payments/{id}/cancel/` → `cancel`.
- POST `/api/v1/salary-payments/{id}/post/` → `post`.

### /api/v1/audit-events/

Viewset `AuditViewSet`.


Other endpoints include GET health/, version/, bootstrap/, dates/convert/ and reports/{report}/ under /api/v1/. ReportsView selects the supported report and checks model permissions.

## Browser views and service logic

| Function in invoices/views.py | Flow |
| --- | --- |
| catalogue | Requires login and company context, searches company item codes and descriptions, resolves rates for the supplied date and includes section availability |
| index | Builds a new company invoice or retrieves an existing company-scoped invoice, checks permissions, parses posted items and invoice JSON, delegates saving, then redirects to grouped print |
| grouped_bill_lines | Groups eligible Foam lines and calculates display totals, retaining individual lines where grouping would lose required detail |
| grouped_bill | Retrieves the scoped invoice, prepares print totals and renders grouped/index.html |
| customer_details | Resolves an OpeningBalance and renders the customer statement, with a VAT variant |
| monthly_details | Resolves customer and term opening balance, aggregates invoices and payments by Nepali month |
| term_monthly_details | Aggregates the signed-in company's monthly transactions for a term |
| update_loop | Advances month iteration for the monthly report calculations |

Route definitions and argument meanings are in [invoices/urls.py](invoices/urls.py). In customer_details the id is an opening-balance ID. In monthly_details it is a customer ID. The index route with id 0 and cs_id creates a new invoice.

save_legacy_invoice in invoices/services.py validates every row, dimensions, allocations, amounts and company accounts. It recalculates totals on the server, obtains numbering, saves lines and invokes stock reconciliation in a transaction. Request IDs support retry handling. The selected fiscal term controls numbering. A missing selection falls back to a term containing the date, then the latest term.

operations/stock/billing.py computes outstanding deductions from movement history. returnable_stock limits returns to eligible coded lines. shortage_policy resolves the posting user's group rules in Stop, Warn, Ignore priority order. reconcile compares prior deductions with the requested allocation and posts the difference. Warn requires a confirmation token. Reprinting reads the invoice without deducting stock again.

unpost_legacy_invoice checks the user permission setting, company PIN and eligibility, returns the bill to draft, optionally restores eligible stock and records an audit event. Inventory unposting in operations/stock/services.py validates the company PIN, reverses the original addition and records InventoryReversal. Completion and transfer services perform stock changes inside transactions.

In operations/views.py, BaseViewSet handles filtering, permissions and optional Idempotency-Key requests. DocumentViewSet routes posting and cancellation to services and validates document updates. InvoiceViewSet adds grouping, preview and PDF actions. ReceiptViewSet handles posting, allocations and cheque changes. ReportsView computes summaries. Inspect get_queryset overrides and operations/ownership.py when adding a resource because company scoping varies by resource.

## Templates and JavaScript

| Template / script | Functions and purpose |
| --- | --- |
| invoice/index.html | convert synchronizes the Nepali input with the AD date. beforeSubmit recalculates the bill, validates stock selections and submits serialized invoice data. This page is the editable document |
| static/run.js | generateTableRow creates positional invoice cells. parseFloatHTML and parsePrice handle numeric display. updateNumber updates displayed row numbering. updateInvoice calculates displayed dimensions, rates, tax, quantities and totals and builds line data. onContentLoad attaches editing and row handlers |
| static/invoice/catalogue.js | attachStockControls adds each row's search controls. lookup requests catalogue data. searchCatalogue renders matching codes and effective prices. applyItem fills the selected row. stockDetails serializes code and section allocations. validateStockRows detects a changed bill date that requires refetching |
| invoice/grouped/index.html | Renders saved grouped lines, serial numbers and totals for printing. When auto_print is set, a load listener calls window.print. dimensions.html is reused for dimension formatting |
| invoice/customer_details.html | Tabulator supplies a searchable transaction table. convertToNepaliBS formats dates. total, final and update_balance support totals and running balances. customFilter and updateFilter drive filtering. getSelectedIds and sendForm support the page's selection action. Print and Excel handlers produce report output |
| invoice/monthly_details.html | Creates monthly tables for one customer. Date conversion, totals, balances and filtering are local to those tables. downloadXlsx writes the report workbook |
| invoice/monthly_details_term.html | Creates company monthly report tables with their own data and totals. Shares the same families of date, balance, filter and export helpers |
| stock/itemtype/change_form.html | Extends the Django change form and uses Bootstrap tabs for Item & rates and Add inventory. Includes inventory_panel.html |
| stock/itemtype/inventory.html | Reuses inventory_panel.html when inventory validation needs to display errors |
| stock/progress.html | Uses Bootstrap tabs for progress, recording completions and history. Its inline script preserves the selected tab during date navigation |
| stock/item-preview.js | Updates the StoreItem display preview from the Owner's metadata placeholders as fields change |
| invoice/shortage.html | Displays a server-generated shortage confirmation and resubmits the pending invoice with its confirmation token |

Report pages use Tabulator, SheetJS and date conversion libraries. Some pages load Luxon from a CDN. The invoice editor and catalogue scripts handle interactive entry, while report scripts consume server-rendered statement data and print templates render saved values. Keeping these entry points separate lets the print page avoid editable invoice handlers.

The report templates currently duplicate several JavaScript functions. When fixing a date, running balance or filtering issue, inspect all three statement templates. Match the event API to the bundled Tabulator version. Django-rendered values require safe JSON serialization or appropriate escaping before they become JavaScript data.

Invoice row code relies on cell positions, including a hidden internal item ID. Coordinate changes to the header, existing rows, generateTableRow, stockDetails and updateInvoice. Use display-hidden cells consistently so appended catalogue controls align with Item. Increment static asset versions when browser caches would otherwise retain incompatible scripts.

## Admin integration

invoices/admin.py registers customer transaction inlines, Owner settings, user profiles and fiscal reports. Owner edits require superuser access. CustomerHistoryInline scopes by company and optionally by the latest opening term. Invoice actions are custom routes on MyInvoiceAdmin.

operations/stock/admin.py owns catalogue forms, dated rates, inventory history, unpost forms, warehouse transfers and order progress. OwnerAdmin supplies company scoping. ItemTypeForm creates fields from Owner.stock_item_description_field. StockPolicy remains editable within Owner and through its authorized direct admin page.

Jazzmin dashboard navigation is configured in foam_industry/jazzmin_settings.py. A hidden menu entry and model permission are separate concerns. Route methods must enforce permissions independently of menu visibility.

## Maintenance and verification

Use the virtual environment for manage.py commands. Settings read DJANGO_DB_PATH for SQLite and select PostgreSQL when POSTGRES_DB is configured. For a rehearsal, point migrations and tests at a disposable database.

scripts/migrate_sqlite.py migrates a copy, verifies original records and publishes a new database. manage.py assign_owners prompts separately for regular invoices, VAT invoices, payments and opening balances. Each category commits independently, skips existing ownership and can be resumed.

Tests live under operations/tests. Run focused checks for the changed workflow and manage.py check. Model changes require migrations. Changes to posting services should verify totals, failed-operation rollback, repeat submissions and company isolation. Browser calculation changes also need a real browser check because template rendering alone cannot verify JavaScript events or printing.

This document inventories the current models and routes. OpenAPI and serializer definitions provide the detailed request schemas and validation rules for API callers.
