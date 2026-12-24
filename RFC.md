# Owner-based orders, stockhouses and invoicing

**Status** — The Django admin and legacy invoice editor implement the workflows below. Each company needs its own item codes, rates and payment channels. The existing desktop invoice workflow continues to use its API grouping and pricing rules.

## 1. Orders and daily completion

The dashboard provides **Job Orders**, **Customers**, **Store Inventory** and **StoreItems**. The read-only Operations menu is hidden. Job Orders uses the existing `operations.stock` order workflow. Purchase orders remain available under **Stock → Orders**.

1. In **StoreItems**, create a product code and its description. This defines the item without changing its quantity.
2. In **Job Orders**, enter the business date and one or more lines. Choose the company's store items and enter the planned quantity and optional **Remarks** for each. Save the order. The app assigns the number automatically, such as `JOB-000002` or `PO-000003`. Existing numbers are preserved. The owner is the signed-in user's company and is hidden on the order form. For either order type, choose an optional **Supplier** from Customers. A blank supplier means **Owner (in-house)**.
3. Open **Progress** and choose **Mark complete**. Confirm the date and destination section. This posts all remaining quantities to stock in one transaction. The default destination is the user's preferred warehouse or the owner's **Default** warehouse, in **FromJob (Order)**.
4. Check **Store Inventory** for the resulting quantities. For partial production, use **Move to stock** on individual lines first. If 4 of 10 pieces have already entered stock, marking the job complete adds only 6. Repeating the action adds nothing.

Staff can create, view, edit and delete job orders before any stock has been posted. After the first completion, the order and its lines are protected against edits and deletion to preserve the movement history. The order remains available for further completions until all lines are finished.

For submission, choose **Print job order** in the saved job's row on the Job Orders list or on its progress page. The printout identifies the issuing company, order number, business date and supplier or in-house designation. It lists each item, planned quantity, unit and remarks, with space for signatures. Printing does not record a completion or change stock.

Open **Progress** on an order. Select the date to see each line's ordered, completed and remaining quantities through that day. An order is **Completed** only when every line is complete. A day with no work carries forward the preceding balance. There is no midnight reset or need to copy an incomplete order.

Example for a job order of 10 mattresses and 4 pillows:

| Date | Entered that day | Remaining at close | Order status |
| --- | --- | --- | --- |
| 1 June | 4 mattresses | 6 mattresses, 4 pillows | Incomplete |
| 2 June | 3 mattresses, 4 pillows | 3 mattresses | Incomplete |
| 3 June | 3 mattresses | 0 | Completed |

For a purchase order, record only goods actually received. Each **Move to stock** submission records one line, quantity, business date and destination section. A single line can be split between sections or warehouses. The completion, movement, balance update and audit event commit together. A repeat submission with the same request ID cannot add stock twice. The server rejects future dates, dates before the order, quantities above the outstanding amount and another owner's destinations. Order details become read-only after the first completion.

The existing `operations.StockItem`, `StockMovement` and `StockBalance` models remain the stock ledger. A section maps to one `operations.Location`. Order entry alone creates no movement. Use one receiving workflow per physical batch. The existing production reports and purchase receipts can also add stock, so a batch entered here must be excluded from those postings. Linking those workflows and adding a correction/reversal action are outstanding integration work.

## 2. Warehouse setup and access

Each owner gets a warehouse initially named **Default** with code `DEFAULT`. The warehouse form shows the signed-in user's company as its read-only owner. Staff can edit the name and physical location, and change the code of other warehouses. Codes are unique within the owner. The reserved `DEFAULT` code identifies the fallback warehouse. Each warehouse starts with **FromJob (Order)** as its default section, including for purchases. Staff can rename any section. A section keeps its ledger location and default status after renaming. Only unused, non-default sections can move to another warehouse of the same owner.

The signed-in user's `UserSystem.owner` determines the order and destination scope. The user's preferred warehouse overrides the owner's default only within that owner. Set it on the user's profile in admin. A profile without an owner cannot create stock orders. Staff need the relevant Django model permissions for orders, order lines, warehouses and sections. Recording a completion requires `stock.view_order` and `stock.add_completion`.

**Store Inventory** shows balances by owner, warehouse, section and item. A transfer creates a negative movement at the source and a matching positive movement at the destination in one transaction. A transfer preserves the owner's total quantity. Stock already recorded at older locations needs an explicit owner and section mapping before it can be selected on a new invoice.

### Add inventory from a StoreItem

Open a saved item in **StoreItems**. Use **Item & rates** to edit the description and dated rates. The **Add inventory** tab shows the current quantity in the user's default warehouse and **FromJob (Order)** section. Enter a date through today and a positive quantity in the item's unit.

- **Manual** is the hidden default. The form leaves **JobID** blank and adds the quantity directly.
- For **From Job Order** stock, use **Progress** on the job. The quantity counts toward that job's completion. Later, **Mark complete** adds only the remaining quantity.

Saving inventory is separate from editing the item's description and rates. Each entry records the operator and destination. Repeating a submission does not add the quantity again.

The **Inventory history** table below the form shows the selected item's manual additions and job or purchase completions across the company's warehouses. The newest entries appear first. Each row shows the date, quantity, type, JobID where applicable, and warehouse section. A JobID links to the job's progress page.

**Unpost** requires a reason and the company's PIN. It records a compensating withdrawal in the original section on today's date and keeps the original row, operator and reason in history. It restores the outstanding quantity on a linked order from that date onward. A reversal is allowed only once and requires sufficient stock in that section. Enter a corrected quantity as a new addition.

## 3. Customers

Customers are **Company** or **Individual**. Existing customers initially receive Company. The admin list and API list default to Company. Select Individual or All customers to change the filter. The API accepts `customer_type=company`, `individual` or `all`. Direct customer lookup and history remain available for both types.

### Customer history by owner

Keep one customer record when a customer buys from several Tripathi companies. Use the signed-in user's `UserSystem.owner_id` to scope the customer's transactions. For example, a Tripathi Mattress user opening a shared customer sees only Mattress invoices, VAT invoices, payments, opening balances and totals. The customer type filter is independent of the company filter.

| Model | Ownership |
| --- | --- |
| `Invoice` | Add an indexed `owner` foreign key to `Owner`. Both regular and VAT invoices use it. Invoice items and numbers inherit ownership through the invoice. |
| `Payment` | Add the same foreign key. Set it on manual payments and on payments created from receipts. |
| `OpeningBalance` | Add the same foreign key. Replace the customer–term uniqueness rule with uniqueness by owner, customer and term, so two companies can carry different balances for the same customer. |
| `CustomerReceipt` | Add the same foreign key. Require the receipt, linked payment and any allocated invoices to belong to the same owner. |

Set ownership on the server when creating a record. Preserve it when the original user changes companies. Filter by owner before applying date, fiscal term or VAT filters. Use the same scope for customer balances, monthly statements, sales totals, exports, print views and API responses. Direct links and edit, unpost and delete actions must enforce the same boundary. A user without an assigned owner sees no company transactions.

For existing records, backfill ownership from verified company records. A user's current profile alone cannot establish the owner of an older bill. Keep ambiguous records out of company views until reviewed. Reconcile each company's balances before requiring ownership on all records.

**Acceptance check** — Give one customer invoices, payments and opening balances in both Foam and Mattress for the same term. Sign in under each company and verify that the rows and totals match only that company. A direct link to the other company's invoice must reveal no details.

## 4. Owner-specific invoices

See [Invoice item descriptions](RFC-invoice-item-descriptions.md) for the JSON structure, validation and rendering rules for each product family.

Each `Owner` represents a separate company. The signed-in user's `UserSystem.owner` selects the issuing company for a new invoice. Configure the invoice layout and item catalogue explicitly on that company so a name change cannot alter its billing rules. Store the issuing owner and layout on each invoice. Open an existing invoice using its stored owner and layout, even if its creator switches owner. Require an explicit mapping for historical invoices with ambiguous ownership.

| Company | Layout and catalogue | Product details shown on the bill |
| --- | --- | --- |
| Tripathi Foam | Foam | Retain the current foam dimensions, density, rate and grouped print layout. |
| Tripathi PE Foam | PE Foam | Grade, thickness, width, roll length, quantity, unit and unit price. |
| Tripathi Furniture | Sofa / furniture | Model, configuration, dimensions, fabric or finish, quantity and unit price. |
| Tripathi Mattress | Mattress | Quality name, height in inches, length, width, area in sq ft, rate per sq ft and quantity. |

Use shared customer, owner, tax, discount, payment, totals and print sections. Keep the original invoice rows as the source for grouped printing. A line can be entered manually without a warehouse item. Only lines with a warehouse item code participate in stock checks and deductions. For a coded line, select stock from any section of any warehouse belonging to the owner. Each new selection uses one section for the entire line. Existing split allocations are preserved until the item is fetched again.

### Warehouse item codes and rates

Use **StoreItems** to enter warehouse item codes and dated rates for the signed-in company. A new code creates its linked stock item. Existing codes retain their ledger links. Keep rates, warehouse balances, payment accounts and shortage policies scoped to that company. A warehouse item code identifies a product type. The warehouse and section identify where its stock is held.

#### Company-defined item fields

Set `Owner.stock_item_description_field` under **Admin → Invoices → Owners**. The default is:

```json
{"code":"string","description":"string","height":"number","display_as":"$code$ $height$ "}
```

The Item Type form displays **Code**, **Description** and **Height** as individual inputs. The code is a string, so `001` keeps its leading zeroes. Height is entered as a number. The read-only **Item** preview replaces each `$field$` with its value, trims outer spaces and updates as the user types. For code `001` and height `6.5`, the item name is **001 6.5**. The description is saved separately and appears in the name only if the template includes `$description$`.

Use a string code, individual field names with type `string` or `number`, and a `display_as` template referencing defined fields. The form stores the code in `ItemType.code` and the other values in `meta_json`. The template belongs to the owner. A previously saved invoice keeps its original description.

| Record | Fields and behavior |
| --- | --- |
| Item type | Example mattress fields include `height`, `fabric_weave` and `material_design`. For that company, use a template such as `$code$ $height$ in $fabric_weave$ $material_design$`. The invoice lookup treats mattress height as inches. |
| Rate entry | Each item type has a dated list of `effective_from_date`, floating-point `rate` and `description`. Keep prior entries so staff can look up rates for earlier bills. |
| Stock mapping | The linked `StockItem` tracks ledger movements. Keep the product code distinct from the warehouse code and resolve it within the signed-in owner's catalogue. |

**Rate rule** — Use the latest rate effective on or before the invoice date. For example, a rate starting 1 July applies to a 1 July bill, while a 30 June bill uses the preceding rate. Show the effective date and rate description. If there is no applicable rate, show a message and leave the row's rate unchanged. Convert the selected rate to the invoice's decimal precision before pricing. Preserve the chosen rate and description on the saved invoice.

**Tripathi Foam** — Fetch in the search modal fills **R** (`Items.rate`) with the catalogue rate. The editor recalculates **Rate** (`Items.calculated_rate`) using the existing Foam formula. For example, with MM = 2 and R = 75, Rate is 150 per item. Changing the dimensions recalculates Rate using the same R.

**Tripathi Mattress** — Each quality has a name based on its height in inches, fabric weave and material design. Fetch the quality and its rate per square foot. Calculate surface area from length × width in feet. The line total before tax and discounts is area per mattress × rate per sq ft × quantity. Height identifies the quality and does not multiply the area. See the [mattress example](RFC-invoice-item-descriptions.md#mattress-pricing).

### Invoice row lookup

Each editable row in the [invoice editor](invoices/templates/invoice/index.html) has a magnifying-glass button labelled **Search warehouse items**.

1. Search by code, name or description in the modal. Each result shows its applicable rate and effective date.
2. Select a warehouse section and click **Fetch** on the matching result. The editor fills in the code, description, measurements and rate while preserving quantity and tax choices. Closing the modal leaves the row unchanged.
3. Select **Use manual entry** to clear the stock selection and retain the row for manual pricing.
4. Validate the code and allocations on the server. Keep the row controls out of the printed bill. Reopening or reprinting a saved bill uses the stored details rather than looking up today's rate.

## 5. Availability and accounting

Superusers manage stock policies on the **Owner** page. Each role is a Django group assigned on the user's profile. Set one shortage rule per company and group. Staff with Stock Policy permissions can manage their company's rules directly at `/stock/stockpolicy/`. Default to **Stop** when no rule applies. The server checks the combined demand for each item and section against locked balances when posting. The draft screen shows availability, but the posting check is authoritative.

| Policy | Insufficient stock |
| --- | --- |
| Stop | Reject posting and show available and requested quantities. |
| Warn | Show the shortage and require explicit confirmation. Reconfirm if the shortage changes. |
| Ignore | Allow posting without a prompt. Record the shortage and policy in the audit trail. |

The posting service permits negative balances only for authorized legacy invoice sales. Ordinary transfers and material issues remain subject to availability checks. If multiple group policies apply, use the strictest one. Configure policies under **Admin → Invoices → Owners**.

**Save & Print** posts the bill and automatically deducts the selected quantities for coded lines from their warehouse sections in the same transaction. This is the requested double accounting behavior. A retry or reprint must never deduct stock twice.

### Unpost permissions and PIN

Only Django superusers can create, edit or delete an **Owner** and its payment accounts and stock policies. Staff with Owner view permission can read their assigned company's details. A superuser sets the company's **Unpost PIN** on the Owner page. Use 4 to 8 digits, including leading zeros. Leave the field blank when editing an Owner to keep its current PIN. Store only the hash and keep the PIN out of audit records.

The signed-in user must enter the issuing company's PIN and a reason each time they unpost an invoice, VAT invoice or Store inventory entry. This includes manual additions and job or purchase completions. A missing, unset or incorrect PIN blocks the reversal before any bill, stock or order changes.

For invoices and VAT invoices, **Deny** hides Unpost and blocks direct requests. **Approve** is the default and requires invoice view and change permissions. Store unposting requires item change permission and, for linked completions, order view and completion add permissions.

**Unpost** and **Delete** offer a stock return only for invoice lines with a warehouse code, a matching allocation and an outstanding deduction. Return at most the quantity deducted for each item and section. Manual lines never add stock. A bill with no eligible lines shows the normal confirmation without a stock choice.

**Unpost** lets the user choose **Return items with warehouse codes** to restore eligible quantities to their original sections, or **Keep deductions** to leave stock as it is. Both choices return the bill to draft. **Cancel** leaves the bill posted. Record the reason and choice in the audit trail. Keep the movement history independent of editable invoice lines because the legacy form replaces those lines when saving.

**Delete** offers the same stock choices when deductions remain. Return only quantities still outstanding. If Unpost already restored the stock, show a normal deletion confirmation with no further stock movement. Record the choice and original movement references in the audit trail. Cancelling leaves both the bill and stock intact.

**Reposting rule** — Compare the edited quantities with the outstanding deductions for each item and section. After **Return items**, deduct the revised quantities in full. After **Keep deductions**, apply only the difference. For example, changing a retained deduction of 10 units to 7 returns 3. Changing the warehouse restores the old section and deducts from the new section in one transaction. An unchanged bill with retained deductions creates no additional movement.

## 6. Owner payment accounts

Each owner starts with cash and credit accounts. Configure bank accounts and named mobile or QR channels under **Admin → Invoices → Owners**. Each channel references a bank account of the same owner.

The legacy invoice editor records the paid amount. Payment method and reference are handled outside this editor. Reprinting never creates another payment or stock movement.

Staff enter partial or mixed payments manually using the existing customer-level `Payment` records. Keep the invoice's single payment method. Do not automatically create, allocate or reverse these manual payments when saving, unposting or deleting a bill.

## Rollout

1. Back up the selected database, apply the migrations and verify the default warehouse for every owner. Assign staff profiles and permissions. Review customer classifications.
2. Pilot one job and one purchase over several days. Reconcile completed quantities against stock movements by section. Check a repeat submission and an attempted cross-owner entry.
3. Map historical stock, approve the transfer and correction workflow, then pilot the owner-specific invoice layouts and payment accounts.
4. Verify stock deductions, both Unpost and Delete choices, reposting and concurrent stock checks before enabling negative-stock policies.
