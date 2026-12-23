# Mattress from specification to delivery

Open the [filled Mattress register](Mattress%20example.xlsx). The sample uses a kit containing materials for two single mattresses. For real entries, copy the [blank register](../Blank%20register.xlsx) and follow the [entry guide](../workflow.md).

| Step | Where to enter | What the example records |
|---|---|---|
| 1. Register the parties | Contacts | Demo Sleep Shop in Butwal is MATT-C01. Sample Bedding Supply is MATT-S01. |
| 2. Receive kits | Stock, Moves, Lines and Bills | Receive three core and cover kits in MATT-L01 under MATT-GR01. Three at NPR 5,900 gives a vendor bill of NPR 17,700. |
| 3. Fix the specification | Jobs and [job order](../Word/Job%20Order.docx) | Open MATT-J001 for two 1,900 × 900 × 150 mm single mattresses with quilted covers. Record recipe M1 revision 2. |
| 4. Assemble and inspect | Moves, rows 7–9 | Issue one kit into WIP and record consumption. After checking dimensions and covers, receive two accepted units into Finished as MATT-L02. |
| 5. Record labour | Rates and Time | Suman’s assembly and inspection entry uses MATT-RT2. Eight hours at NPR 200 gives NPR 1,600 gross. |
| 6. Ship and collect | Moves, Lines, Bills and Money | Ship both units under MATT-D001. Two at NPR 6,500 plus NPR 500 delivery gives NPR 13,500. Apply NPR 8,500 against MATT-B001. |

## Check the result

The client owes NPR 5,000. One kit remains in Raw and one is in WIP for MATT-J002. **Start** shows NPR 48,850 across the bank accounts and NPR 2,150 cash.

**Try a changed specification.** Open MATT-J003 for a different layer or cover. Assign a new product ID if the variant is stocked separately and enter the new recipe revision in Specification. Preserve MATT-J001 and MATT-L02 for tracing later warranty cases. Use the recipe register below if you need to list each layer.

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

Open [Mattress production](Mattress.xlsx).

1. **Create the product recipe** in Recipes. Enter one line per layer or component, including the quantity per unit and layer sequence. Use the same recipe ID and revision across those lines. Add a new revision for a specification change.
2. **Start a batch and issue material** in WorkOrders and MaterialUsage. Set the planned output quantity and recipe revision. Post actual component issues and returns in StockMovements and link each movement to its recipe line where applicable.
3. **Inspect and receive finished stock** in ProductionChecks and FinishedStock. Record measured dimensions, accepted and rejected quantities, and rework. Add a finished stock row for each released lot and link its receipt movement.
4. **Handle returns or warranty claims** in WarrantyCases. Link each case to the original lot or unit, dispatch, and invoice. Record the resolution and link any replacement shipment.

### 4. Dispatch, pay, and reconcile

1. Enter customer shipments in **Dispatch** and post the stock issue. Link the detailed invoice line when available.
2. In [Workers](02_workers.xlsx), approve **Attendance**, allocate work to the run, batch, or work order in **WorkAllocation**, and enter approved pay in **Payroll**.
3. In **Transactions**, record customer receipts, supplier payments, expenses, and petty income in the company's own accounts. Use **Allocations** to link payments and receipts to the relevant invoice, supplier bill, payroll line, or advance.
4. At close, enter physical counts in **StockCounts** and approved differences in **StockMovements**. Count finished stock by variation and batch. Compare actual material use with the recipe and review rejects or warranty cases by lot. Reconcile each bank account or cashbox in **Reconciliations**.

### Example for a new record

When a mattress adds a different foam layer, enter a full new recipe revision with the new component and all applicable existing layers. Select the new revision for the next work order and retain the previous revision for traceability.

</details>
