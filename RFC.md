# Owner-based orders, stockhouses and invoicing

**Status** — Initial order tracking, warehouse setup and customer types are implemented. The remaining sections describe proposed work.

## 1. Orders and daily completion

The Django app `operations.stock` uses the app label `stock`. In **Admin → Stock → Orders**, choose **Job Order** for production or **Purchase Order** for incoming goods. A purchase order requires a supplier. Both need an order number, business date and at least one line with an active stock item and a positive quantity in its stock unit. Numbers are unique per owner and order type.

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

Each owner gets a warehouse named **Default** with code `DEFAULT`. Warehouses have a name, physical location and code unique within the owner. Each warehouse starts with **FromJob (Order)** as its default section, including for purchases. Additional sections can identify receiving, finished goods, inspection or dispatch.

The signed-in user's `UserSystem.owner` determines the order and destination scope. The user's preferred warehouse overrides the owner's default only within that owner. Set it on the user's profile in admin. A profile without an owner cannot create stock orders. Staff need the relevant Django model permissions for orders, order lines, warehouses and sections. Recording a completion requires `stock.view_order` and `stock.add_completion`.

The next stockhouse phase adds a balance screen by owner, warehouse, section and item. A transfer creates a negative movement at the source and a matching positive movement at the destination in one transaction. A transfer preserves the owner's total quantity. Stock already recorded at older locations needs an explicit owner and section mapping before it can be selected on a new invoice.

## 3. Customers

Customers are **Company** or **Individual**. Existing customers initially receive Company. The admin list and API list default to Company. Select Individual or All customers to change the filter. The API accepts `customer_type=company`, `individual` or `all`. Direct customer lookup and history remain available for both types.

### Customer history by owner — proposed

Keep one customer record when a customer buys from several Tripathi companies. Use the signed-in user's `UserSystem.owner_id` to scope the customer's transactions. For example, a Tripathi Mattress user opening a shared customer sees only Mattress invoices, VAT invoices, payments, opening balances and totals. The customer type filter is independent of the company filter.

| Model | Proposed ownership |
| --- | --- |
| `Invoice` | Add an indexed `owner` foreign key to `Owner`. Both regular and VAT invoices use it. Invoice items and numbers inherit ownership through the invoice. |
| `Payment` | Add the same foreign key. Set it on manual payments and on payments created from receipts. |
| `OpeningBalance` | Add the same foreign key. Replace the customer–term uniqueness rule with uniqueness by owner, customer and term, so two companies can carry different balances for the same customer. |
| `CustomerReceipt` | Add the same foreign key. Require the receipt, linked payment and any allocated invoices to belong to the same owner. |

Set ownership on the server when creating a record. Preserve it when the original user changes companies. Filter by owner before applying date, fiscal term or VAT filters. Use the same scope for customer balances, monthly statements, sales totals, exports, print views and API responses. Direct links and edit, unpost and delete actions must enforce the same boundary. A user without an assigned owner sees no company transactions.

For existing records, backfill ownership from verified company records. A user's current profile alone cannot establish the owner of an older bill. Keep ambiguous records out of company views until reviewed. Reconcile each company's balances before requiring ownership on all records.

**Acceptance check** — Give one customer invoices, payments and opening balances in both Foam and Mattress for the same term. Sign in under each company and verify that the rows and totals match only that company. A direct link to the other company's invoice must reveal no details.

## 4. Owner-specific invoices — proposed

See [Invoice item descriptions](RFC-invoice-item-descriptions.md) for the proposed JSON structure, validation and rendering rules for each product family.

Each `Owner` represents a separate company. The signed-in user's `UserSystem.owner` selects the issuing company for a new invoice. Configure the invoice layout and item catalogue explicitly on that company so a name change cannot alter its billing rules. Store the issuing owner and layout on each invoice. Open an existing invoice using its stored owner and layout, even if its creator switches owner. Require an explicit mapping for historical invoices with ambiguous ownership.

| Company | Layout and catalogue | Product details shown on the bill |
| --- | --- | --- |
| Tripathi Foam | Foam | Retain the current foam dimensions, density, rate and grouped print layout. |
| Tripathi PE Foam | PE Foam | Grade, thickness, width, roll length, quantity, unit and unit price. |
| Tripathi Furniture | Sofa / furniture | Model, configuration, dimensions, fabric or finish, quantity and unit price. |
| Tripathi Mattress | Mattress | Quality name, height in inches, fabric weave, material design, length, width, area in sq ft, rate per sq ft and quantity. |

Use shared customer, owner, tax, discount, payment, totals and print sections. Keep the original invoice rows as the source for grouped printing. A line can be entered manually without a warehouse item. Only lines with a warehouse item code participate in stock checks and deductions. For a coded line, select stock from any section of any warehouse belonging to the owner. Split the line into allocations when it draws from multiple sections. The sum of allocations must match the stock quantity in the item's unit.

### Warehouse item codes and rates

Define each company's warehouse item types in code and attach the list to its `Owner`. Keep rates, warehouse balances, payment accounts and shortage policies scoped to that company. A warehouse item code identifies a product type. The warehouse and section identify where its stock is held.

| Record | Fields and behavior |
| --- | --- |
| Item type | `code` is a string, preserving leading zeroes and letters. `meta_json` holds `name`, `description` and `measurement`. Illustrative mattress entry: `{"name":"6-inch Jacquard Foam Core","description":"Jacquard weave, layered foam core","measurement":{"unit":"piece","height_in":6}}`. |
| Rate entry | Each item type has a dated list of `effective_from_date`, floating-point `rate` and `description`. Keep prior entries so staff can look up rates for earlier bills. |
| Stock mapping | Map the item type to an existing `StockItem` for ledger movements. Keep the product code distinct from the warehouse code and resolve it within the signed-in owner's catalogue. |

**Proposed rate rule** — Use the latest rate effective on or before the invoice date. For example, a rate starting 1 July applies to a 1 July bill, while a 30 June bill uses the preceding rate. Show the effective date and rate description. If there is no applicable rate, show a message and leave the row's rate unchanged. Convert the selected rate to the invoice's decimal precision before pricing. Preserve the chosen rate and description on the saved invoice.

**Tripathi Foam** — Both Fetch and modal selection fill **R** (`Items.rate`) with the catalogue rate. The editor recalculates **Rate** (`Items.calculated_rate`) using the existing Foam formula. For example, with MM = 2 and R = 75, Rate is 150 per item. Changing the dimensions recalculates Rate using the same R.

**Tripathi Mattress** — Each quality has a name based on its height in inches, fabric weave and material design. Fetch the quality and its rate per square foot. Calculate surface area from length × width in feet. The line total before tax and discounts is area per mattress × rate per sq ft × quantity. Height identifies the quality and does not multiply the area. See the [mattress example](RFC-invoice-item-descriptions.md#mattress-pricing).

### Invoice row lookup

In [the invoice editor](invoices/templates/invoice/index.html), give every editable row, including newly added rows, an optional warehouse item code, a **Fetch** button and a magnifying-glass button labelled **Search warehouse items**.

1. Enter an exact code and click **Fetch** to populate that row's description, measurement and applicable rate. Preserve its quantity and tax choices. An unknown code leaves the row intact and shows an error beside it.
2. Click the search icon to open a modal for that row. Search by code, name or description within the owner's list. Show the code, name, measurement and applicable rate. Selecting an item fills its code and runs the same lookup. Closing the modal leaves the row unchanged.
3. A blank code permits manual description and pricing. Clearing a code removes its stock selection. A changed code must be resolved before posting so a stale selection cannot deduct another item.
4. Validate the code and allocations on the server. Keep the row controls out of the printed bill. Reopening or reprinting a saved bill uses the stored details rather than looking up today's rate.

## 5. Availability and accounting — proposed

Configure the shortage policy for each user role on the **Owner** model. Default to **Stop** when the owner has no rule for the role. The server checks the combined demand for each item and section against locked balances when posting. The draft screen shows availability, but the posting check is authoritative.

| Policy | Insufficient stock |
| --- | --- |
| Stop | Reject posting and show available and requested quantities. |
| Warn | Show the shortage and require explicit confirmation. Reconfirm if the shortage changes. |
| Ignore | Allow posting without a prompt. Record the shortage and policy in the audit trail. |

The current ledger blocks negative balances in both the service and database. Before enabling Warn or Ignore, replace the nonnegative constraint with a controlled posting path that permits negative balances only for authorized sales. Keep ordinary transfers and material issues subject to availability checks. Test simultaneous sales and retries against the same stock.

**Save & Print** posts the bill and automatically deducts the selected quantities for coded lines from their warehouse sections in the same transaction. This is the requested double accounting behavior. A retry or reprint must never deduct stock twice.

**Unpost** opens a confirmation dialog asking whether to return the items to stock. Choose **Return items** to restore the outstanding deductions to their original sections, or **Keep deductions** to leave stock as it is. Both choices return the bill to draft. **Cancel** leaves the bill posted. Record the reason and choice in the audit trail. Keep the movement history independent of editable invoice lines because the legacy form replaces those lines when saving.

**Delete** offers the same stock choices when deductions remain. Return only quantities still outstanding. If Unpost already restored the stock, show a normal deletion confirmation with no further stock movement. Record the choice and original movement references in the audit trail. Cancelling leaves both the bill and stock intact.

**Reposting rule** — Compare the edited quantities with the outstanding deductions for each item and section. After **Return items**, deduct the revised quantities in full. After **Keep deductions**, apply only the difference. For example, changing a retained deduction of 10 units to 7 returns 3. Changing the warehouse restores the old section and deducts from the new section in one transaction. An unchanged bill with retained deductions creates no additional movement.

## 6. Owner payment accounts — proposed

Each owner configures its own cash account, credit/receivable account, bank accounts and named mobile or QR channels. Each channel references a default bank account of that owner. A channel identifies how money arrived. Its linked bank receives the entry.

Before **Save & Print**, choose exactly one invoice payment method. Cash uses the owner's cash account. Credit leaves the amount outstanding against the customer. Online / QR lists all active channels for the owner and shows the destination bank. Bank transfer lists the owner's active bank accounts. Record a payment reference where applicable. Validate ownership and availability again at posting, save the chosen channel and account on the transaction, and print the payment summary. Reprinting must never create an additional payment or stock movement.

Staff enter partial or mixed payments manually using the existing customer-level `Payment` records. Keep the invoice's single payment method. Do not automatically create, allocate or reverse these manual payments when saving, unposting or deleting a bill.

## Rollout

1. Back up the selected database, apply the migrations and verify the default warehouse for every owner. Assign staff profiles and permissions. Review customer classifications.
2. Pilot one job and one purchase over several days. Reconcile completed quantities against stock movements by section. Check a repeat submission and an attempted cross-owner entry.
3. Map historical stock, approve the transfer and correction workflow, then pilot the owner-specific invoice layouts and payment accounts.
4. Verify stock deductions, both Unpost and Delete choices, reposting and concurrent stock checks before enabling negative-stock policies.
