# Company operations and billing system

Foam, PE Foam, Sofa and Mattress are separate companies. Each keeps its own stock, workers, clients, vendors, money and document numbers. An authorized person can work in several companies by switching the active company. Every screen and printout should identify that company.

The [Excel workflow](excel-file-templates/workflow.md) and Word forms are usable now. The sections below describe the proposed extension to the Django application. Automatic import, approval permissions, stock posting, payroll and bank matching are planned features.

## A complete example

A customer orders ten foam pads. The supervisor issues job **FOAM-J001**. The storekeeper sends one block to the workshop. Once inspection accepts ten pads, the store receives them under a new lot. Shipping removes those ten pads. Billing adds NPR 500 delivery to ten pieces at NPR 650, producing **FOAM-B001** for NPR 7,000. The bank receives NPR 4,000. The customer owes **NPR 3,000**.

These fictional records can be followed in the [Foam workbook](excel-file-templates/Foam/Foam%20example.xlsx), [job order](excel-file-templates/Word/Job%20Order%20example.docx) and [bill](excel-file-templates/Word/Bill%20example.docx). The example uses AD dates, NPR, and zero tax and discount for easy comparison. Use the actual approved amounts for a live bill.

## What staff see

After company selection, open a working list of due jobs, low or held stock, unsigned time, overdue bills and unmatched bank entries. Let staff click a count to see the underlying records. Limit each list and export to their role.

| Role | Main actions | What needs review |
|---|---|---|
| Sales | Create or find a client, capture specifications, agree delivery, prepare a bill | Customer terms, order changes and outstanding money |
| Production supervisor | Release a job, assign work, inspect output and sign time | Rejected units, shortages, rework and late jobs |
| Storekeeper | Receive, issue, transfer, count and dispatch by item and lot | Count differences, held stock and delivery evidence |
| HR | Maintain worker details, preserve pay history and calculate approved earnings | Missing hours, rate changes, overlaps and payout differences |
| Accounts and cashier | Post purchases, receipts, bank entries and petty vouchers | Missing proofs, duplicate entries and unmatched statements |
| Company manager | Approve corrections, complete the period review and authorize access | Exceptions, company totals and changes after close |

The workbook is for a trusted company operator. Where staff need only a job sheet or customer bill, give them the corresponding Word form. In Django, limit access to pay rates and balances to authorized staff, including during searches and exports.

## Records and connections

The first version needs a small number of forms. Each repeated fact has an owner. For example, the dispatch changes stock, the bill establishes the amount owed, and a receipt reduces that amount.

| Excel tab | Proposed application records | How they connect |
|---|---|---|
| Start | Company, accounting period and user membership | Company code selects a separate set of records. An opening date sets the starting point. |
| Contacts | Party, contact and address | One party may be client, vendor or both. Keep terms, active status, tax ID and billing address. Add other contacts and shipping addresses as needed. |
| Jobs | Job order, planned materials, operations and inspection | A job refers to a sales order or stock build. Keep the agreed specification and revision on the job. |
| Stock | Item, stock unit and location | A unique item code identifies each stocked variant. Compute quantities from movements. |
| Moves | Lot, stock movement, receipt and dispatch | One row records a quantity between two places, linked to a job and source document where applicable. |
| Rates | Worker and pay rate history | One worker may have many dated rates. A worker can exist without a login. |
| Time | Work segment and approval | Link the job, worker, rate, start, finish, break and accepted units. |
| Lines and Bills | Sales invoice, purchase bill and detailed lines | Link goods to their receipt or dispatch. Charge lines such as delivery use a description without an item code. |
| Money | Bank or cash entry, supporting voucher and payment allocation | Each payment is evidenced once and may settle several bills. Transfers share one matching reference. |
| Accounts | Bank account, cashbox and reconciliation | Each account has its own opening and dated closing checks. Keep the external statement or count separate from the calculated book balance. |

### Prepare a job

Capture customer, delivery location, due date, output item, quantity, unit and specification. List expected inputs and operation order on the [job order](excel-file-templates/Word/Job%20Order.docx). The supervisor checks material availability, assigns a worker and releases the job. A reservation reduces the quantity available to promise. Physical stock changes when the store actually issues the material.

Use **Planned**, **In progress**, **On hold**, **Complete** and **Cancelled**. Retain the date and user for each transition. Keep a job open while work or inspection is outstanding. Record accepted, rejected and reworked quantities separately. Closing requires an explanation for any difference from plan and disposition of unused inputs. After an issue, cancellation includes returning or accounting for the materials already taken.

| Company | Detail staff need on the job | Trace after delivery |
|---|---|---|
| [Foam](excel-file-templates/Foam/workflow.md) | Grade, block lot, L × B × H in stated units, quantity and offcuts | Follow the output lot back to the block and cut reference. |
| [PE Foam](excel-file-templates/PE%20Foam/workflow.md) | Parent roll, thickness, width, measured length, weight and output rolls | Record conversion loss, trim and remnants in consistent units. |
| [Sofa](excel-file-templates/Sofa/workflow.md) | Model, set size, dimensions, fabric, colour, planned materials and stages | Connect the delivered set to the order and any later repair. |
| [Mattress](excel-file-templates/Mattress/workflow.md) | Size, recipe revision, layer order, cover, batch and inspection result | Trace a warranty case through the original lot and recipe revision. |

### Store raw, unfinished and finished items

The compact workbook uses Raw, WIP, Finished, Hold and Scrap as stock locations. WIP is work in progress. Vendor, Client, Opening, Count, Used and Made describe the other side of a movement. The application can add named stores and bins within those five location types.

- At receipt, compare delivered goods with the purchase order. Record the actual quantity, supplier lot, delivery reference and receiving bin. Send questionable goods to Hold and record inspection before release.
- Issue material from Raw to WIP under a job. Return unused quantities to Raw. For a change of item, record consumption of the input and receipt of the distinct output. For example, record a partly assembled sofa frame as a WIP item if it must be counted separately.
- Release only inspected units to Finished. Dispatch against the delivery reference and customer. For a return, identify the original delivery and inspect the item in Hold before releasing, repairing or scrapping it.
- At count time, compare each item, unit, lot and location with the signed count. Post differences as approved adjustments with reasons. A sale of a tracked scrap item also requires a stock issue.

For each item and location, **on hand = incoming quantity − outgoing quantity**, including opening movements. Available stock excludes reservations and stock withheld from sale. Keep pieces, kilograms and metres separate unless a documented conversion applies. For a job, compare like units when calculating yield. Use actual material issues less returns, approved labour and explicitly assigned expenses for a basic job cost.

### Record worker time and pay

Give each worker a stable ID. Keep joining and leaving dates, supervisor, role and active state. Record a new rate version with its effective date and approval for every change. The workbook asks staff to select the rate ID in force. The application should select the latest eligible version on the work date and preserve the rate used on approved time.

Record each job segment once. Detect overlapping shifts, negative breaks, duplicate time and missing approvals. If a shift crosses a rate change or payroll boundary, split it there. Hourly gross uses worked hours after breaks. For piece or day pay, multiply approved units by the agreed rate. Allow approved overtime, advances and deductions to be reviewed separately. Freeze a payroll period after approval, link actual payouts to pay lines, and carry failed payouts as outstanding.

### Manage clients, vendors and billing

Search by company and contact ID before creating a party. Review possible duplicates by name, phone or verified registration number. Preserve identifiers and phone numbers as text. Use the client role for sales, vendor for purchases, and Both when needed. Keep contact details current while preserving the name and address printed on an issued document.

For purchases, match order, receipt and supplier bill quantities. Verify the supplier's original number within that vendor and company. Allow service bills without a goods receipt. For sales, bill actual delivered goods plus agreed services. Calculate line amounts from quantity and unit rate. Apply bill discounts and tax once. Keep balances and due dates visible for each party.

Reuse the current bill editor for dimension entry and the grouped view for presentation. Keep individual items under the saved invoice, including service descriptions. Store physical measurements with their unit. The existing derived MM billing measure needs a separate field from measured dimensions. Preserve source values and rate precision when displaying a rounded grouped rate.

### Manage banks, expenses and petty cash

Use a separate account ID for each bank, petty float and receipt drawer. Record a transaction date, account, amount, direction, party or purpose, proof, reviewer and any linked document. A direct expense needs one voucher. When a vendor bill already represents that expense, its payment settles the bill. A payment split between two bills carries one bank proof with separate allocations.

Record transfers between the company's accounts as a matched pair with the same amount, date or explained timing difference, and reference. Match bank entries to statement lines by account, amount, date and reference. Record genuine missing fees once. List pending deposits and payments until cleared. Preserve the statement date and the original transaction date.

The petty cash custodian keeps vouchers with payee, purpose, date, amount and approval. In the sample, a NPR 2,000 float falls to NPR 1,650 after a courier expense. A bank transfer of NPR 350 restores the float. A separate drawer receives NPR 150 from the sale of empty cartons. Count each box and have a reviewer investigate any difference before close.

For a sale between companies, the seller records dispatch, sale and collection. The buyer records goods received, purchase and payment. Match them by the shared external document reference. Each side retains independent approval, document IDs, bank records and stock balances.

## How the Django application will work

Keep one Django project with separate modules for company access, parties, manufacturing, inventory, HR, billing and accounts. Use a relational database with transaction support and company-scoped keys. The web forms and the Excel importer call the same posting functions. A completed posting writes all related rows together and records the operator, timestamp, source and approval.

1. **Company access.** Store company membership and permissions separately from worker records. Enforce the selected company on every view, lookup, report and import. Validate that every linked record belongs to it. Use a unique number sequence per company, document type and term.
2. **Consistent posting.** Save drafts without changing balances. Post approved receipts, stock movements and payments atomically. Recheck available stock when committing concurrent issues. Link corrections to the original entry and keep the history. Lock closed periods and log any approved reopening.
3. **Money and dates.** Store NPR amounts as decimals with two places. Retain higher precision for measurements and rates. Keep an AD business date, a separate timestamp and the local timezone. Display BS and AD using the existing date conversion functions.
4. **Reporting.** Offer per-company views of open jobs, stock and lot history, worker time and gross earnings, client and vendor balances, expenses, small receipts, bank positions and cash differences. Reconcile each report to its detailed rows. Keep the cashbook and any later general ledger connected through the original document ID.

### Connect existing invoices safely

The current app uses [invoice models](../invoices/models.py), [invoice views](../invoices/views.py) and [editor calculations](../invoices/static/run.js). Its primary and VAT settings point to separate SQLite files. Before migration, identify the owning company for each legacy record. Keep a mapping from source database, model and old primary key to its new company and record ID. Review uncertain ownership before posting.

- Preserve the existing customer, invoice, item, term and payment references. Add a permanent company link to issued records. A user changing companies must keep earlier invoices under their original owner.
- The current customer balance uses invoice amounts remaining after payment at billing, then subtracts separate payment records. Match a receipt already reflected in the invoice to that payment before importing cash movements. In the example NPR 7,000 less NPR 4,000 leaves exactly NPR 3,000. Treat returns and discounts as adjustments when they have no cash movement.
- Set one opening cut-off per company. Preserve an explicitly recorded zero opening. Reconcile older unpaid bills to the opening schedule so imported history cannot add the same amount twice.

### Import contract

Use the [blank register](excel-file-templates/Blank%20register.xlsx) as the first supported layout. An import preview should show the company, source file, count of new records, repeated IDs, conflicts and rows needing correction. Give every error a sheet, row, field and action.

1. Read **Start A6:C6** for company ID, company name and opening date. Match the ID against the user's authorized company. For training examples, use a separate practice database. In each entry table read the headers in row 5 and the entries from row 6. Skip unused rows containing only calculated cells.
2. Stage contacts, stock item codes, workers, rates and accounts before jobs and transactions. Group Bills with Lines by bill ID even when the lines appear first. Link time to rates, movements to jobs, and payments to accounts and bills. Resolve company and document references before posting.
3. Validate required IDs, date order, allowed units and status, active parties, rates, quantities, approvals, account ownership, duplicate vendor numbers and transfer pairs. Recompute totals from input values. Compare them with the sheet’s results and report mismatches.
4. Use a unique key of **company + record type + external ID**. Ignore an identical retry. Present different values under an existing ID for review. Post each approved batch atomically and retain its source references. Record explicit corrections and keep prior versions.
5. Match counts and balances with signed stock counts, account statements, cash counts, payroll records and unpaid invoices. Show a summary of created, skipped and rejected rows. The earlier detailed templates require their own mapping if used for historical data.

## Rollout and acceptance

Pilot one company with a single job and a count of its actual stores and accounts. Compare the results below with a practice run, then introduce one company at a time with its own opening balances.

| Test | Expected outcome |
|---|---|
| Cut ten pads and ship all ten | Finished pads return to zero. One block remains in Raw and one in WIP for the next job. |
| Log 09:00–17:30 with 30 minutes off | Eight hours at NPR 200 produces NPR 1,600 gross. An earlier approved rate stays in history. |
| Receive the remaining NPR 3,000 on FOAM-B001 | Due becomes zero and the linked bank increases once. |
| Pay a courier and refill the float | The only expense is NPR 350. Petty cash returns to NPR 2,000. |
| Resubmit a file or change a posted amount | A repeat creates no new entries. A changed amount is held for review. |
| Switch from Foam to Sofa | Only authorized Sofa records are visible. A Foam account or lot on a Sofa entry is rejected. |

## Research behind the design

The examples and company codes are invented. The following references informed the operating procedures. Local approval limits, payroll rules and tax treatment are company settings to confirm before deployment.

- Work orders define the product, quantity, materials and stores. Job cards capture actual work, timing and completed quantity. [ERPNext work orders](https://docs.frappe.io/erpnext/work-order) and [job cards](https://docs.frappe.io/erpnext/job-card)
- Material picking, production and finished receipt are distinct events. A semi-finished item can be tracked between operations. [Odoo three-step manufacturing](https://www.odoo.com/documentation/18.0/applications/inventory_and_mrp/manufacturing/basic_setup/three_step_manufacturing.html) and [ERPNext semi-finished goods](https://docs.frappe.io/erpnext/track-semi-finished-goods)
- Workers record time against tasks and pay changes take effect on specified dates. [ERPNext timesheets](https://docs.frappe.io/erpnext/timesheets) and [Frappe HR salary assignments](https://docs.frappe.io/hr/salary-structure-assignment)
- Party records connect billing identities, contacts, addresses and terms to transactions. [ERPNext customers](https://docs.frappe.io/erpnext/customer) and [suppliers](https://docs.frappe.io/erpnext/supplier)
- Bank records identify the company account and support matching posted vouchers to statement entries. [ERPNext bank accounts](https://docs.frappe.io/erpnext/bank-account) and [bank reconciliation](https://docs.frappe.io/erpnext/bank-reconciliation)
- Petty cash uses a designated custodian, documented payments and a separate review of the count. [Cornell petty cash procedures](https://finance.cornell.edu/accounting/topics/pettycash)
