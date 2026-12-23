# PE Foam from parent roll to dispatch

Open the [filled PE Foam register](PE%20Foam%20example.xlsx). The example uses rolls as the stock unit. The figures are fictional. For real entries, copy the [blank register](../Blank%20register.xlsx) and use the [entry guide](../workflow.md).

| Step | Where to enter | What the example records |
|---|---|---|
| 1. Register the parties | Contacts | Demo Pack House in Birgunj is PE-C01. Sample Roll Supply is PE-S01. |
| 2. Receive rolls | Stock, Moves, Lines and Bills | Receive three 1,200 mm × 50 m rolls, lot PE-L01, against PE-GR01. Three at NPR 2,400 gives a purchase bill of NPR 7,200. |
| 3. Prepare the job | Jobs and [job order](../Word/Job%20Order.docx) | Open PE-J001 for two 600 mm × 50 m rolls. Put the width and length in the specification. |
| 4. Split and inspect | Moves, rows 7–9 | Issue one parent roll to WIP, record it as Used, then receive two narrower rolls as PE-L02. The width halves and each roll retains the 50 m length. |
| 5. Record work | Rates and Time | Kiran’s PE-RT2 rate applies on 2 December. Eight hours of slitting and measuring earns NPR 1,600 gross. |
| 6. Deliver and collect | Moves, Lines, Bills and Money | Dispatch PE-D001. Two rolls at NPR 2,950 plus NPR 500 delivery bring PE-B001 to NPR 6,400. Apply NPR 3,000 to leave NPR 3,400 due. |

## Check the result

One parent roll is in Raw and one is in WIP for PE-J002. Both narrower rolls have shipped. The sample has NPR 53,850 in banks and NPR 2,150 in cash. Review each **Accounts** gap separately.

**Try a partial roll.** If you issue by length, set up a separate item in metres before its first movement. For 50 m issued and 12 m returned unused, record 38 m consumed and 12 m returned from WIP to Raw under the same job. Keep the lot reference. Use the roll register below for individual serials, weights and conversion details.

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

Open [PE Foam production](PE%20Foam.xlsx).

1. **Open a run** in Runs. Record the planned item, date, shift, machine, and supervisor. Issue raw material in StockMovements using the run ID as the production reference. Record unused material returned.
2. **Receive rolls** in Rolls. Give each physical roll a roll ID and link it to the run and a stock lot. Enter width and thickness in mm, length in metres, measured net weight, and quality status. Post a stock receipt into the appropriate released or hold location.
3. **Convert or slit rolls** in Conversion. Use one conversion reference for the job. Enter a line for each output roll, sheet lot, remnant, or scrap lot. Post the parent roll issue once and link each output receipt.
4. **Match rolls to dispatch** in RollDispatch. After entering the Dispatch row in this company’s workbook, link each shipped roll to its dispatch line. Record the actual length or weight shipped.

### 4. Dispatch, pay, and reconcile

1. Enter customer shipments in **Dispatch** and post the stock issue. Link the detailed invoice line when available.
2. In [Workers](02_workers.xlsx), approve **Attendance**, allocate work to the run, batch, or work order in **WorkAllocation**, and enter approved pay in **Payroll**.
3. In **Transactions**, record customer receipts, supplier payments, expenses, and petty income in the company's own accounts. Use **Allocations** to link payments and receipts to the relevant invoice, supplier bill, payroll line, or advance.
4. At close, enter physical counts in **StockCounts** and approved differences in **StockMovements**. Count partial rolls and remnants. Compare measured input and output weights and review held or rejected rolls before reconciling stock. Reconcile each bank account or cashbox in **Reconciliations**.

### Example for a new record

If a parent roll is slit into two saleable rolls and one reusable remnant, create three output lines under one conversion reference. Give each new roll its own ID and link it to the parent roll. Record one parent issue and three output receipts.

</details>
