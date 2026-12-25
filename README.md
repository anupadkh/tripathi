# Tripathi Foam Industries

The Django admin handles customers, invoices, VAT invoices, payments, job and purchase orders, warehouse inventory and statements. Each **Owner** represents a company. A user’s assigned Owner determines which records they see and which invoice layout opens.

[Installation](#installation) · [Existing data](#existing-data) · [First-time setup](#first-time-setup) · [Daily work](#daily-work) · [Reports](#reports) · [Troubleshooting](#troubleshooting)

## Installation

These instructions use Windows PowerShell, Python 3.13 and SQLite for local development. Run commands from the directory containing `manage.py`. The examples use the virtual environment directly so activation is optional.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Reuse an existing working `.venv` by skipping the first command. Django reads environment variables from the current shell. See [.env.example](.env.example) for the available settings. When `POSTGRES_DB` is set, Django selects PostgreSQL. For the SQLite instructions below, clear it in this shell.

```powershell
Remove-Item Env:POSTGRES_DB -ErrorAction SilentlyContinue
```

### Start with an empty database

Use a new filename so you can experiment independently of existing data. If you already have records, follow [Existing data](#existing-data) instead. In PowerShell, stop if any command fails and resolve the error before continuing.

```powershell
$env:DJANGO_DB_PATH = Join-Path $PWD 'tripathi-demo.sqlite3'
if (Test-Path $env:DJANGO_DB_PATH) { throw 'Choose a new database filename.' }
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py setup_roles
```

Enter the administrator credentials when prompted. Migrations create the tables. `setup_roles` creates or updates Billing, Factory, Accounts and Payroll groups and resets their permissions to the command defaults. Assign users separately. A fresh database has no companies, customers, stock or sales.

### Start the server

Use the same shell in which you selected the database.

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Open [the dashboard](http://localhost:8000/) and sign in. Expect a **Workspace** menu with Job Orders, Customers, Store Inventory and StoreItems, subject to permissions. Press Ctrl+C to stop the server. In a new shell, set `DJANGO_DB_PATH` again before starting. Otherwise Django uses `db.sqlite3` in the project root.

## Existing data

For an existing SQLite database, stop the server and run [migrate_sqlite.py](scripts/migrate_sqlite.py) against the latest trusted file. The script copies the source, migrates the copy, checks original rows and foreign keys, and writes a new file only after verification. It refuses to overwrite existing files.

```powershell
.\.venv\Scripts\python.exe scripts\migrate_sqlite.py --source backup.sqlite3 --owner-id 1
```

The example applies to the Foam Industries backup where all unassigned transactions belong to Owner 1. Confirm the company before using this option. Already assigned rows retain their Owner. For a database with all records assigned, omit `--owner-id`. If unassigned records span several companies, review their ownership individually before proceeding.

Select the path printed after **Verified database** in the same shell. Replace the example filename below with the one the script printed. If you already have a verified copy, start here.

```powershell
$env:DJANGO_DB_PATH = (Resolve-Path .\migrated-20261225-090255.sqlite3).Path
.\.venv\Scripts\python.exe manage.py showmigrations
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Use your existing login. Check the company, customer balances and reports before entering new records. Keep the original database as a backup. For later upgrades, pass your current working database as `--source` so the copy includes your latest entries.

To take a separate backup of the selected SQLite database, choose a new output filename.

```powershell
.\.venv\Scripts\python.exe manage.py backup_database --output "backup-$(Get-Date -Format yyyyMMdd-HHmmss).sqlite3"
```

### Assign unowned records interactively

After migration, select the intended database with `DJANGO_DB_PATH` and back it up first. Run one command for all four categories.

```powershell
.\.venv\Scripts\python.exe manage.py assign_owners
```

The command shows the database path and prompts separately for regular invoices, VAT invoices, payments and opening balances. It skips empty categories. Each prompt shows the record count and available Owner IDs and names. Invoice prompts also show line item counts. Enter an ID only if every unassigned record in that category belongs to the same company. Press Enter alone to skip the category or Ctrl+C to stop.

Each category saves immediately to the selected database. Existing assignments and earlier batches are preserved. Payments also assign linked unowned receipts. If a linked receipt belongs to another company or a duplicate opening balance would result, the affected batch rolls back. Run the command again to resume with the remaining records.

## First-time setup

Complete these steps as a superuser. For an existing installation, check the existing records before adding anything.

1. **Create the company.** Open [Owners](http://localhost:8000/invoices/owner/) and choose **Add owner**. Enter its name, address, PAN and contact details. Select the invoice layout for Foam, PE Foam, Mattress or Sofa / furniture. Saving creates a **Default** warehouse with the **FromJob (Order)** section and Cash and Credit accounts.
2. **Choose the item fields.** The Owner’s **Stock item description field** controls the StoreItems form. The default requires Code, Description and a numeric Height. The display template uses placeholders such as `$code$ $height$`. Keep the default for the example below.
3. **Create a fiscal term.** In [Terms](http://localhost:8000/invoices/term/), enter a title and the start and end dates in AD. Choose a period covering your first bill. At least one term is needed to number new invoices. Reports use the bill date, so check the dates even when posting succeeds outside the selected term.
4. **Assign your own user.** Open [Users](http://localhost:8000/auth/user/), select your account and fill the **User system** section. Select the Owner and Billing term. Leave Preferred warehouse blank to use Default. Save and reopen the dashboard. Even superusers need this assignment for company transactions.
5. **Set up staff.** Give each operator a separate login, enable Staff status, assign their Owner and select the appropriate groups. Check [Groups](http://localhost:8000/auth/group/) for model permissions. The built-in groups cover the operations API and billing. Grant the relevant **stock** permissions separately for StoreItems, orders and inventory. Recording order completions requires order view and completion add permissions. Payment and opening balance entry require their own add permissions.
6. **Configure corrections and shortages.** A superuser sets the company’s **Unpost PIN** on the Owner page. Use 4–8 digits. Leaving the field blank on later edits keeps the current PIN. On each user profile, **Approve** permits eligible invoice unposting with invoice view and change permissions. **Deny** blocks it.

### Stock policies

In **Owners → Stock policies**, a role means a Django group. Add one rule per group for the company. When **Save & Print** would take more than the selected section holds, the posting user’s group determines the result.

| Policy | Result |
| --- | --- |
| Stop | Blocks posting and shows the shortage. This is the default. |
| Warn | Requires confirmation before allowing negative stock. |
| Ignore | Allows negative stock without a prompt. |

If several groups match, the strictest rule wins in the order Stop, Warn, Ignore.

## Daily work

### Add a customer and opening balance

1. Open **Workspace → Customers**. Search by name, phone, address or PAN before adding a customer. The list defaults to Company. Select Individual or All to find other customers.
2. Enter the name, customer type and contact details. Save and reopen the customer. The same customer can buy from several companies. Each company sees its own transactions.
3. In **Opening balances**, add the fiscal term and the amount owed at its start. Save the customer. Use one opening balance per customer, company and term. A new entry of zero automatically carries forward the calculated outstanding balance. Check the saved amount before using it in a statement.

### Add an item and stock

1. In **Workspace → StoreItems**, add a unique code such as `M08`, a description and the fields required by your Owner. Check the Item preview. Save and reopen the item.
2. In **Item & rates**, add an effective date, rate and description. Save. Add another dated rate when prices change. Invoice search uses the latest rate effective on or before the bill date.
3. For stock already on hand, open **Add inventory**, enter the date and quantity, then click **Add inventory**. Check the section, updated quantity and **Inventory history**. A manual addition goes to the default section of your preferred warehouse, or the company’s Default warehouse if you have no preference.
4. Use **Store Inventory** to check balances by item and section. Use **Transfer** to move a quantity to another section. For additional storage, use [Warehouses](http://localhost:8000/stock/warehouse/) and [Sections](http://localhost:8000/stock/section/).

### Record a job or purchase order

1. Open **Job Orders** and add an order. Choose Job Order or Purchase Order, set the date and select a supplier from Customers. Leave Supplier blank for in-house work. Add at least one Store item, quantity and optional remarks. Save to generate the number. **Print job order** appears in the list for jobs.
2. Open **Progress**. Use **Record completion** to choose a line, quantity, date and destination section. Click **Move to stock**. Repeat on later days for partial deliveries. For a job, **Complete job → Mark complete** moves all remaining quantities to the selected section.
3. Use **Progress through** and **Show** to check completed and remaining quantities on a date. **Stock history** lists the recorded entries. Each completion adds stock automatically, so enter that quantity only once.

### Create and print an invoice

1. Open the customer and click **Add New Invoice**. Check the Nepali date and its AD equivalent. Enter a VAT Bill No. for a VAT invoice. Leave it blank for an estimate.
2. Click the magnifying glass under **Item**. Select the warehouse section, search by code or description and click **Fetch**. Check the effective date, description and rate. If you change the bill date, fetch the item again.
3. Enter dimensions where applicable and the quantity. For mattresses, length × width in inches ÷ 144 gives square feet. For Foam, the fetched rate fills **R**. For a manual line such as delivery, enter the description, rate and quantity without selecting a warehouse item.
4. Use **+** for another row. Review Tax, Inc, discount, Paid and Balance Due. Click **Save & Print** once. Posting deducts coded items from their selected sections. Manual lines leave inventory unchanged. The grouped bill opens for printing. To print again, use **View → Print grouped bill** from the customer’s invoice list.

**Worked example** — In a Mattress company, add 10 units of M08 with a rate of NPR 100 per sq ft effective today. Fetch M08 from that section and enter 72 × 36 inches and quantity 2. Leave Inc blank for a tax-exclusive rate. Expect 18 sq ft per unit, NPR 1,800 per unit and NPR 3,600 before tax and discounts. After posting, the section should show 8 units.

### Enter a payment or correct a record

- **Payments** — Open the customer’s Payments tab. Enter the amount, payment mode and date. A Nepali date in `YYYY-MM-DD` format sets the AD date. Select the term where applicable and save. Record later or mixed payments separately. Avoid entering the same amount in both Paid on the invoice and Payments.
- **Invoice corrections** — Find the posted bill under Invoices or VAT Invoices. Select **Unpost**, enter the company PIN and reason, then choose whether to return eligible coded items or keep the deduction. The bill becomes a draft. Edit and repost it, or delete the draft. Only outstanding coded quantities can be returned. Bills with active allocations or certain payments may be ineligible.
- **Inventory corrections** — In **StoreItems → Add inventory → Inventory history**, use **Unpost** on the entry. Enter the company PIN and reason. The reversal requires enough stock in the original section and restores outstanding order quantities for linked completions. Enter a corrected quantity separately.

## Reports

| Report | Where to open it |
| --- | --- |
| Customer balance | **Customers** shows Total due and Outstanding balance. Open the customer for transaction details. |
| Customer statement | [Opening balances](http://localhost:8000/invoices/openingbalance/) → select the customer and term → **Open Statement** or **Open Monthly Statement**. Use the VAT links for VAT sales. |
| Company sales and dues | [Terms](http://localhost:8000/invoices/term/) → select a period. Review totals and open **Monthly Statement** or **Monthly VAT Statement**. |
| Stock on hand and history | **Store Inventory** shows current quantities. Open **StoreItems → Add inventory** for additions and reversals. |
| Job or purchase progress | Open the order’s **Progress** page and select a date. |

Customer statements need an opening balance for that customer and term. Statement access requires view permissions for invoices, payments and opening balances. Use **Print Table** to print or save a PDF through the browser. Use **Download Excel** or **Download Table** for an XLSX file. Monthly statements group transactions by Nepali month.

For sales, purchases, production, expenses, payroll and cash/bank summaries through the API, see [Operations](operations/README.md) and the [API documentation](http://localhost:8000/api/v1/docs/). See [Desktop](desktop/README.md) for the separate desktop client.

## Troubleshooting

- **Existing records appear missing** — Check the selected database, the user’s Owner and the customer type filter. A recent opening balance can limit the customer history shown. Set **Default term** to No on the user profile to see older entries. If a migrated database has unassigned records, use [Existing data](#existing-data).
- **No invoice number** — Create a term and select it on the user profile. Without a selected term, the invoice form uses the term covering the bill date or the most recent configured term.
- **No rate or stock** — Check the item’s effective dates and the selected warehouse section. Confirm the quantity in Store Inventory.
- **Missing action or permission error** — Check Staff status, the assigned company and model permissions. For invoice unposting, also check the user’s Approve setting and the company PIN.
- **Old invoice layout** — Open a fresh tab or refresh with Ctrl+Shift+R after saving any work. The invoice editor holds unsaved entries in the browser.

For implementation details, see [RFC.md](RFC.md).
