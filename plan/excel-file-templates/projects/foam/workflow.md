# Foam Excel entry workflow

These six workbooks are blank forms for one foam operation and its shared departments. Start with the master records and use the same IDs throughout. The headers define a proposed import format. The Django app will need an importer and field mapping before it can ingest these files.

## How to add a new value

1. Find the worksheet in the table below. Search by ID and name first to avoid creating a duplicate.
2. Click the first empty row below the header. Type or paste **values only**. Press Tab in the last cell of the Excel table, or type directly below it, to extend the table. For a bulk paste, check that the table includes every pasted row.
3. Give a new record a permanent text ID, such as `ITM-0001`, `LOT-0001`, or `MOV-0001`. Have the record owner assign IDs from a shared sequence, or use an existing unique system ID. Keep IDs stable when records are renamed. Each multi-line document shares a reference such as `RCV-0001`, while each line gets its own ID.
4. For a field ending in `_id` that references another sheet, copy the existing ID exactly. For a new supplier, item, worker, account, or location, add its master row first. For a new type or status, agree on its code and meaning before adding it to Excel validation and the future import mapping.
5. Choose a value from the dropdown when supplied. Entry areas are formatted through row 1001. If a register grows beyond that, extend its formatting and validation using the last prepared row.
6. Enter AD dates as actual Excel dates displayed as `yyyy-mm-dd`. Convert from BS before entry and keep the original date on the supporting document. Use numeric cells for quantities, dimensions, hours, and amounts. Leave optional fields blank when unknown or inapplicable. Enter zero for a measured zero.
7. Keep row 1 and the worksheet names intact. Save as `.xlsx`. Keep personal payroll records and financial workbooks in an access-controlled shared folder, and keep only masked references for bank account numbers.

## Which form to fill

| Workbook | Sheet | Add a row when… |
|---|---|---|
| [01 Setup](01_setup.xlsx) | Entities | You register a business entity. Fill its ID, name, and active flag. |
| | CostCentres | You set up a foam or shared department under an entity. |
| | Locations | You add a store, bin, hold area, or in-transit location. Associate it with the entity and relevant cost centre. |
| | ItemMaster | You add a stock item. Set its stock unit and lot tracking flag. Use mm for dimensions and kg/m³ for density. |
| | Parties | You add a supplier, customer, or other counterparty. Enter the existing customer or supplier reference where one already exists in the system. |
| | Categories | You add an expense or income category, such as maintenance or scrap sales. |
| [02 Workers](02_workers.xlsx) | Workers | You onboard a worker. Enter the entity, default cost centre, start date, and worker type. Add an end date and deactivate the existing row when they leave. |
| | PayRates | You approve an initial rate or a rate change. Use a new row with its effective date and keep the previous rows. |
| | Attendance | You record a worker’s shift, regular hours, overtime, or absence. |
| | WorkAllocation | You allocate shift time or accepted pieces to a cost centre, batch, and operation. Link to the attendance row. |
| | Payroll | You approve a worker’s pay for a period. Enter gross pay, deductions, net pay, and the payout reference when known. |
| [03 Stores](03_stores.xlsx) | StockMovements | Stock opens, arrives, leaves, moves between locations, or is adjusted. |
| | StockCounts | You count an item at a location. Enter the book quantity at the count cut-off and the actual counted quantity in the same unit. Use a separate count line for each tracked lot. |
| [04 Foam Production](04_foam_production.xlsx) | Batches | A batch starts. Record the date, shift, machine, supervisor, planned grade, and status. |
| | Lots | A traceable lot is opened, received, produced, cut, or returned. Capture dimensions and inspection results where applicable. |
| | Cutting | A cut makes saleable pieces, offcuts, or scrap from a source lot. Enter one line per output lot. |
| [05 Purchases and Dispatch](05_purchases_and_dispatch.xlsx) | PurchaseOrders | You order a stock item. Enter one line per ordered item or separately priced quantity. |
| | GoodsReceipts | Goods arrive. Split the receipt by item, lot, and receiving location. Reference the purchase order line when applicable. |
| | SupplierBills | You receive a supplier bill, including an unpaid utility or transport bill. Record the supplier’s bill number and total. |
| | BillMatches | A supplier bill covers one or more goods receipt lines. Record the quantity and amount matched to each line. |
| | Dispatch | Goods go to a customer. Record item, lot, quantity, and location. Link the existing invoice and detailed invoice line when available. |
| [06 Bank, Expenses, and Petty Cash](06_bank_expenses_and_petty_cash.xlsx) | Accounts | A bank account, cash account, or petty cashbox is opened. Give each one its own ID. Amounts in this workbook are in NPR. |
| | Transactions | Money comes in or goes out. Choose the account, direction, transaction type, and a positive amount. Record evidence and approval. |
| | Allocations | One payment or receipt is applied to an invoice, supplier bill, payroll line, or advance. Split it into allocation rows if it covers several records. |
| | Reconciliations | You compare an account balance with the bank statement or count the cashbox. Record both balances and any outstanding bank entries. |

## Step-by-step operating sequence

### 1. Set up records and opening balances

Enter entities first, then cost centres, locations, items, parties, and categories. Set up workers and accounts. Approve a cutover date. Record one opening stock movement per item, location, and lot. Create opening lot rows first for lot-tracked items. Record one opening transaction per account with its balance and direction. Keep the signed count sheets or statements as evidence.

### 2. Buy and receive materials

1. Create a purchase order line for each item being ordered.
2. On delivery, create the lot where tracked and a goods receipt line for each item and lot. Enter the quantity actually received and use a hold location for unapproved goods when applicable.
3. Make one `purchase_receipt` movement in **StockMovements** for each receipt line. Set `source_type` to `receipt`, copy the `receipt_line_id` into `source_ref`, and fill the destination location.
4. When the supplier bill arrives, record it in **SupplierBills** and use **BillMatches** to link the matched receipts. A direct expense with no material receipt uses its expense category and has no receipt match.

### 3. Produce and cut foam

1. Open a batch in **Batches**. Issue raw stock using `production_issue` stock movements linked to that batch. Record unused material returned to the store using `production_return`.
2. Create output lots in **Lots** and record the actual inspection disposition. Receive the outputs with `production_receipt` stock movements linked to the batch.
3. For a cut, keep the source lot ID and give each resulting output lot its own ID with the source as `parent_lot_id`. Add a **Cutting** row for each output and share the same `cut_ref` for that cut.
4. Record the input stock issue once per source lot and actual quantity consumed. Record a receipt for each output lot, including usable offcut or scrap stock where tracked. Use `source_type=cut` and `source_ref=cut_ref` on those movements. Link the operator’s time separately in **WorkAllocation**.

### 4. Transfer, count, and dispatch stock

- For a transfer, post an outbound leg from the sending store to the in-transit location and an inbound leg from in-transit to the receiving store. Use the same `transfer_id`, item, lot, unit, and actual matched quantity. The recipient confirms the inbound leg when goods arrive.
- For a count variance, review the difference, then post an approved adjustment with a positive quantity. Set the destination for gains or the source for losses. Enter the count line ID as the movement’s `source_ref` and link the movement back from **StockCounts**.
- For a dispatch, fill **Dispatch**, then make a `dispatch` stock movement referencing the `dispatch_line_id` with the sending location. Enter the invoice reference after billing. Keep the detailed invoice line reference even when the printed bill groups several lines.

In **StockMovements**, quantities are positive. The source and destination determine which location loses or gains stock. Use the item’s stock unit for the movement and convert supplier or production units before posting. The stock register uses opening and movement rows for balances. Receipt, cutting, dispatch, and count records supply the supporting details.

#### Worked example for a new item

These are sample IDs and quantities. Use your own records in the workbooks.

| Form | Sample entry |
|---|---|
| ItemMaster | Create `ITM-0001` as **Packing film**, stock unit `kg`, type `packaging`, lot tracked `Y`. |
| PurchaseOrders | Create `POL-0001` under `PO-0001` for 50 kg of `ITM-0001` from an existing supplier. |
| Lots | Create `LOT-0001` for `ITM-0001`. Set its source to `supplier` and copy the supplier’s lot reference. |
| GoodsReceipts | Create `RCL-0001` under `RCV-0001` against `POL-0001`. Record the 48 kg actually received into an existing raw store location. |
| StockMovements | Create `MOV-0001` for `purchase_receipt`, `ITM-0001`, `LOT-0001`, 48 kg, and the receiving location. Set `source_type=receipt` and `source_ref=RCL-0001`. Stock increases by 48 kg and 2 kg remains outstanding on the order. |

### 5. Record workers and payments

Approve attendance and overtime daily. Enter work allocations against the corresponding attendance row and check that recorded work hours reconcile to approved hours. At period close, enter approved payroll lines and link the payment in **Allocations** if the payment covers multiple workers or payroll lines.

### 6. Record bank activity, expenses, and petty cash

- For customer money received, enter a `customer_receipt` transaction with direction `in`. Allocate it to the existing invoice or record the advance reference for later application.
- For an expense paid directly, enter an `expense` transaction with direction `out`, its expense category, cost centre, and voucher reference. When paying an existing supplier bill, use `supplier_payment` and allocate the payment to the bill ID.
- For a small cash receipt such as a scrap sale, use `petty_income` and an income category. If stock was sold, use a dispatch movement as well and reference the relevant sale document.
- For a petty-cash top-up, record two `transfer` rows with the same `transfer_id` and amount. Record one out of the bank account and one into the cashbox. Apply the same method between bank accounts.
- For reconciliation, compare the book balance with the statement or physical cash count. For bank accounts, add outstanding inflows and subtract outstanding outflows from the statement balance before comparing with the book balance. Cash counts use zero for outstanding amounts. Investigate the difference and record any approved correction as a transaction.

### 7. Check and hand off for import

1. Check that each populated row has a unique primary ID, referenced IDs exist, and entity, item, location, lot, and unit agree. Check positive quantities and transaction amounts and verify dates against source documents.
2. Compare each supporting stock movement to the corresponding receipt, cut, dispatch, or adjustment. Check transfer pairs and verify that transaction allocations total no more than the payment or receipt.
3. Keep an approved copy for the period. Correct reviewed entries through a referenced reversal or approved adjustment. For reversals, record the original ID and use the opposite money direction or reverse the stock locations.
4. For the future importer, load setup first, then workers, accounts, batches, lots, source documents, stock movements, money transactions, and dependent allocation or reconciliation records. Use workbook, sheet, and stable record ID to detect retries. Reconcile record counts and quantities with the approved copy before opening the next period.
