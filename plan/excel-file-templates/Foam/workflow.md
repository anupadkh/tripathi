# Foam from block to paid order

Open the [filled Foam register](Foam%20example.xlsx). Follow job **FOAM-J001** from a block received on 1 December 2026 to ten seat pads delivered on 3 December. The example is fictional. For real entries, use a copy of the [blank register](../Blank%20register.xlsx) and the [entry guide](../workflow.md).

| Step | Tab and example | Action |
|---|---|---|
| 1. Register the parties | Contacts, rows 6–7 | Sample Home Store is the client. Sample Block Supply is the vendor. Use their separate IDs throughout. |
| 2. Receive the blocks | Stock and Moves, row 6 | Receive three D23 blocks in lot FOAM-L01. Match receipt FOAM-GR01 to the purchase line and bill FOAM-V001 for NPR 3,600. |
| 3. Issue the job | Jobs, row 6 | Prepare [the job order](../Word/Job%20Order%20example.docx) for 10 pads measuring 600 × 500 × 100 mm. Give Mina the specification and record one block issued. |
| 4. Cut and inspect | Moves, rows 7–9 | Transfer one block from Raw to WIP. On cutting, move the block from WIP to Used. Record ten accepted pads from Made to Finished under FOAM-L02. |
| 5. Record labour | Rates and Time | Mina worked 09:00–17:30 less 30 minutes on 2 December. FOAM-RT2 gives 8 hours at NPR 200 and NPR 1,600 gross. |
| 6. Deliver and bill | Moves, row 10 and Lines, rows 7–8 | Dispatch ten pieces under FOAM-D001. Charge ten at NPR 650 plus NPR 500 delivery. Compare the [filled bill](../Word/Bill%20example.docx) with Bills, row 7. |
| 7. Apply the receipt | Money, row 8 | Bank 128 is a receipt of NPR 4,000 linked to FOAM-B001. The remaining NPR 3,000 is due on 10 December. |

## Check the result

**Stock** shows one block in Raw and one in WIP for FOAM-J002. All ten finished pieces have shipped. **Start** shows NPR 58,450 across both banks and NPR 2,150 in cash, including the separate receipts drawer. Check each account’s gap in **Accounts**.

**Try the next entry in a practice copy.** In Money row 13, enter FOAM-T008, 2026-12-04, FOAM-BK1, Sale receipt, FOAM-B001, Sample Home Store and 3,000 in In NPR. Leave Out NPR blank. Add the payment reference and approval. The bill should now show zero due. Compare the updated bank balance with the next statement before changing the count.

## Optional detailed forms

<details>
<summary>Open the earlier six-workbook procedure for additional production and payroll detail</summary>

Use the sequence below if you choose the detailed workbooks. These files have their own tabs and headers. Keep each transaction in one register to avoid counting it twice.

### 1. Set up and enter opening balances

1. In [Setup](01_setup.xlsx), create the company in **Entities**. Enter its cost centres, locations, items, counterparties, and transaction categories in the matching tabs.
2. In [Stores](03_stores.xlsx), enter approved opening quantities in **StockMovements** for each item, lot where tracked, and location.
3. In [Finance](06_bank_expenses_and_petty_cash.xlsx), register each bank account and petty cashbox in **Accounts**. Enter its approved opening balance in **Transactions**.

### 2. Buy and receive materials

In [Purchases and dispatch](05_purchases_and_dispatch.xlsx), enter the order in **PurchaseOrders**, then record actual quantities in **GoodsReceipts**. Post the physical receipt in **StockMovements** and reference the receipt line ID. Enter the supplier's bill in **SupplierBills** and match applicable receipts in **BillMatches**.

### 3. Record production

Open [Foam production](Foam.xlsx).

1. **Open a batch** in Batches. Record the shift, machine, supervisor, and planned grade. Issue raw materials in StockMovements against the batch ID and record unused inputs returned to the store.
2. **Receive produced foam** in Lots. Record each output lot with its grade, measured density, dimensions, and inspection status. Post production receipts into the correct stock location.
3. **Cut a block** in Cutting and Lots. Use one cut reference and record a line for each saleable output, reusable offcut, or tracked scrap lot. Link new lots to their parent block. Issue the consumed source quantity once and post each output receipt.
4. **Link dispatch to the detailed bill** in Lots. Use the released lot ID on Dispatch and enter the detailed invoice line reference. Retain the source dimensions and quantity for grouped printing.

### 4. Dispatch, pay, and reconcile

1. Enter customer shipments in **Dispatch** and post the stock issue. Link the detailed invoice line when available.
2. In [Workers](02_workers.xlsx), approve **Attendance**, allocate work to the run, batch, or work order in **WorkAllocation**, and enter approved pay in **Payroll**.
3. In **Transactions**, record customer receipts, supplier payments, expenses, and petty income in the company's own accounts. Use **Allocations** to link payments and receipts to the relevant invoice, supplier bill, payroll line, or advance.
4. At close, enter physical counts in **StockCounts** and approved differences in **StockMovements**. Count blocks, cut pieces, offcuts, and scrap by grade and lot. Compare batch inputs and saleable yield in a consistent unit. Reconcile each bank account or cashbox in **Reconciliations**.

### Example for a new record

For a cut that produces saleable pieces and a usable offcut, create separate child lots for each output and enter both lines under the same cut reference. Keep the original dimensions and actual piece counts.

</details>
