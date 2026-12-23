# Sofa from customer order to delivery

Open the [filled Sofa register](Sofa%20example.xlsx). The sample uses one complete material kit for a custom sofa. For real entries, copy the [blank register](../Blank%20register.xlsx) and follow the [entry guide](../workflow.md).

| Step | Where to enter | What the example records |
|---|---|---|
| 1. Register the parties | Contacts | Sample Living Rooms in Pokhara is SOFA-C01. Demo Furniture Supply is SOFA-S01. |
| 2. Receive materials | Stock, Moves, Lines and Bills | Receive three frame and upholstery kits under SOFA-GR01. Three at NPR 10,500 gives SOFA-V001 a value of NPR 31,500. |
| 3. Confirm the order | Jobs and [job order](../Word/Job%20Order.docx) | Open SOFA-J001 against SOFA-SO01. Specify three seats, indigo upholstery, 2,100 mm width and the 3 December delivery date. |
| 4. Assemble the sofa | Moves, rows 7–9 | Move one kit from Raw to WIP. Record consumption and release the accepted set as lot SOFA-L02. |
| 5. Approve labour | Rates and Time | Pema’s fitting and inspection entry uses SOFA-RT2. Eight hours at NPR 200 gives NPR 1,600 gross. |
| 6. Deliver and collect | Moves, Lines, Bills and Money | Dispatch the set under SOFA-D001. Enter NPR 22,500 for the sofa and NPR 500 for delivery. Apply the NPR 15,000 receipt to SOFA-B001. |

## Check the result

The outstanding bill is NPR 8,000. One kit is in Raw and another is in WIP for SOFA-J002. The two bank accounts total NPR 41,550. Cash is NPR 2,150.

**Try a component issue.** If fabric, frames and foam are counted individually, add each to **Stock** with its own unit. Record the separate material movements under the same job. Use either the kit or its individual parts when counting consumption. Record unfinished frames as a separate WIP item if they need a physical count. Keep the delivered set’s ID on later repair records.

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

Open [Sofa production](Sofa.xlsx).

1. **Record the order** in WorkOrders and MaterialPlan. Create a work order for the customer order or production run. Enter the model, upholstery, dimensions, quantity, promised date, and material revision. List planned materials separately.
2. **Link actual material use** in MaterialUsage. Post frame, foam, fabric, hardware, and packaging issues or returns in StockMovements, using the work order as the production reference. Link the movement ID for each actual issue or return.
3. **Track workshop stages** in JobStages. Record work date, worker, hours, accepted units, rejects, and rework by operation. Record any additional material issue against the same work order.
4. **Release finished units and track repairs** in FinishedUnits and Repairs. After inspection, add each unit or set and link its finished stock receipt. Add the dispatch line when delivered. Refer to the same unit ID if it later comes in for a repair.

### 4. Dispatch, pay, and reconcile

1. Enter customer shipments in **Dispatch** and post the stock issue. Link the detailed invoice line when available.
2. In [Workers](02_workers.xlsx), approve **Attendance**, allocate work to the run, batch, or work order in **WorkAllocation**, and enter approved pay in **Payroll**.
3. In **Transactions**, record customer receipts, supplier payments, expenses, and petty income in the company's own accounts. Use **Allocations** to link payments and receipts to the relevant invoice, supplier bill, payroll line, or advance.
4. At close, enter physical counts in **StockCounts** and approved differences in **StockMovements**. Review orders waiting for materials, promised dates, work in progress, and actual material and labour by order. Match customer deposits to their advance references or invoices. Reconcile each bank account or cashbox in **Reconciliations**.

### Example for a new record

For a custom three-seat sofa, create one work order and list the frame, foam, and upholstery in MaterialPlan. Post actual issues in Stores, link them in MaterialUsage, and create the finished set only after inspection.

</details>
