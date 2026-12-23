# From job order to payment

Use one workbook per company. Start with a filled example to see how a job moves through the workshop, then save a copy of the [blank register](Blank%20register.xlsx) for your own company. The names, dates, prices, pay rates, balances and account references in the examples are fictional.

| Company | Filled workbook | Walkthrough |
|---|---|---|
| Foam | [Ten seat pads](Foam/Foam%20example.xlsx) | [Cut a block and collect part of the bill](Foam/workflow.md) |
| PE Foam | [Two rolls](PE%20Foam/PE%20Foam%20example.xlsx) | [Split a parent roll and track dispatch](PE%20Foam/workflow.md) |
| Sofa | [One three-seat sofa](Sofa/Sofa%20example.xlsx) | [Build and deliver a custom order](Sofa/workflow.md) |
| Mattress | [Two single mattresses](Mattress/Mattress%20example.xlsx) | [Follow a recipe revision through inspection](Mattress/workflow.md) |

## Print or edit a form

Print the [one-page staff workflow](Word/Workflow.docx) for the desk or workshop.

| Document | Reusable Word form | Worked Foam example |
|---|---|---|
| Workshop instructions and sign-off | [Job order](Word/Job%20Order.docx) | [Job FOAM-J001](Word/Job%20Order%20example.docx) |
| Customer charges and balance due | [Bill](Word/Bill.docx) | [Bill FOAM-B001](Word/Bill%20example.docx) |

Copy the job or bill number into Word exactly as entered in Excel. The Word forms are editable by hand. Copy the amounts from **Bills** after checking them and enter the receipt details from **Money**. Recheck totals after editing Word.

## 1. Prepare the company file

1. Open a copy of the blank register. Enter the company code, name and opening date in **Start**, cells A6 to C6. Use one unique prefix per company, for example `FOAM`. All amounts are in NPR. Enter AD dates as Excel dates and times in 24-hour format.
2. In each register, read the instruction above row 5. Start on row 6. **Yellow cells take entries. Blue cells calculate automatically.** Use dropdowns where shown. Red cells flag entries to check. The totals on Start cover all rows, including rows hidden by filters.
3. Give each new row a unique code in column A, such as `FOAM-J003`. Search first, then use the next unused number. Reuse a code in other columns to refer to the original record. Keep codes stable after sorting, renaming or closing a job.
4. In **Contacts**, add one row per client or vendor. Use **Both** for a business you buy from and sell to. Record the billing name, contact, phone, email, address, payment terms in days and any verified PAN or VAT ID. Keep phone numbers and tax IDs as text. Set an old contact to Inactive to retain its history.
5. In **Stock**, give every material and finished product its own item ID, description and unit. Different grades or sizes that are counted separately need distinct codes. Record each initial quantity in **Moves**, from Opening to the actual store, with the signed count as the document reference.
6. In **Accounts**, give each bank account, petty cash float and receipts drawer a separate ID, short name, type, custodian and opening balance. Record a zero opening explicitly. Use the last four digits to distinguish bank accounts. Opening balances belong only in **Accounts**.
7. In **Rates**, enter the worker ID, name, role, effective date, pay basis, agreed rate and approver. Assign each rate a unique rate ID. For a pay increase, add a new rate row for the same worker so older work stays at its original rate.

## 2. Open and complete a job

The supervisor enters the client, order reference, product, planned quantity, promised date, supervisor and specification in **Jobs**. For work to replenish stock, leave the client blank and enter `Stock build` as the order reference. Prepare a job order with the planned materials, assigned worker and inspection requirements.

Change the status to **In progress** when work starts. The storekeeper enters each physical movement once in **Moves**. Use positive quantities in the unit defined on Stock. Carry the job ID through material issue, consumption, finished output and delivery. Use the receipt or delivery number to link the movement to **Lines**.

| Event | From | To | What to count |
|---|---|---|---|
| Goods received | Vendor | Raw | Actual quantity received by item and lot |
| Issued to a job | Raw | WIP | Input now at the workstation |
| Unused material returned | WIP | Raw | Surplus returned to stores |
| Material consumed | WIP | Used | Actual input consumed by the job |
| Unfinished item created | Made | WIP | New part or assembly with its own item ID |
| Accepted product created | Made | Finished | Released output, with its own item and lot |
| Existing item awaiting inspection | WIP | Hold | Quantity moved aside |
| Held item released | Hold | Finished | Accepted units from the held lot |
| Shipped to a client | Finished | Client | Quantity actually dispatched |
| Count adjustment | Count or actual store | Actual store or Count | Approved gain or loss with a count reference |

**WIP** means work in progress. A piece still on the workshop floor stays in WIP. When an input becomes a different product, remove the consumed input and receive the new output. When the same item simply changes location, use one transfer row. For tracked offcuts, receive a new offcut item into Raw for reuse or into Scrap for disposal. Record a held new output from Made to Hold. Count each unit once.

At inspection, record accepted and rejected quantities, disposition of rejects, and the completion date on the job order. Update **Jobs** and check that released output in Moves agrees with the accepted quantity. Record a replacement or repair under a fresh job ID that references the original order.

## 3. Enter worker time and pay

- Add one **Time** row per uninterrupted work segment or job. Enter the latest applicable rate ID for the worker on that date. Use a separate segment when the job, date or rate changes.
- Enter start, end and break minutes, including zero for no break. A finish time before the start counts as the next day. Check the calculated hours before signing off. For day or piece rates enter the payable days or accepted pieces in **Units**. Split a day across jobs only once in total.
- **Gross NPR** uses hours for an hourly rate and Units for a day or piece rate. The example records 09:00 to 17:30 with a 30-minute break. Eight hours at NPR 200 gives NPR 1,600.
- Review the hours, applicable rate and any overtime or deductions separately before paying. Enter the actual payout in **Money** under Wages with the time ID or approved payroll reference.

## 4. Record purchases, bills and collections

1. Give a vendor bill or client bill an internal ID. In **Lines**, use one row per product or charge and repeat that bill ID. Enter the item, quantity, unit rate and goods receipt or dispatch reference. For delivery and other services, leave Item ID blank.
2. In **Bills**, add one row for the whole bill. Choose Purchase or Sale. Record the contact ID, original supplier bill number or job ID, date and due date. Enter discount and tax as amounts from the document, using zero if neither applies. Review the subtotal and total.
3. When money moves, record the receipt or payment once in **Money**. Choose Sale receipt or Vendor payment. Enter the exact internal bill ID under **Linked ID**. Fill either In NPR or Out NPR. Record the account, party, evidence and reviewer. For one payment covering multiple bills, split the amount across rows with distinct entry IDs and the same bank reference.
4. Check Applied and Due NPR on **Bills**. A partial receipt leaves a balance. A later receipt needs a new Money row linked to the same bill. For a refund against an existing bill, use the opposite cash direction and the same bill ID.

## 5. Count cash and match the bank

- Keep a voucher for every petty expense showing the date, payee, purpose, amount and approval. A courier payment goes in **Money** as Expense, Out NPR, against the petty cash account.
- Refill the cashbox with two Transfer rows using one transfer ID. The bank pays out and the petty cash account receives the same sum. The example pays NPR 350 for a courier and refills NPR 350, restoring the float to NPR 2,000.
- Record small receipts in the receipts drawer. The example records NPR 150 from empty cartons as Other income. If you have already raised a sales bill, use Sale receipt with that bill ID instead.
- Count cash at close. Match bank rows to statement references and enter any missing fees once. In **Accounts**, enter the statement balance or counted cash, uncleared deposits, uncleared payments and check date. Use zeros for cash timing differences. **Gap NPR** equals book balance less statement or count, less pending inflows, plus pending outflows. Investigate any difference.
- The balances cover all entered transactions. Check the figures at the same cut-off and save a dated copy before adding later entries. Keep payroll and bank information accessible to the people who need it.

## 6. Close and hand over

Check for duplicate codes, missing approvals, unknown IDs, negative stock, incomplete lines, unmatched transfers and overdue bills. Compare the actual count to each store balance. Keep signed correction references with the original documents. A red cell highlights common errors, while the reviewer confirms the source documents and linked IDs.

The prepared ranges hold 100 rows per register, except **Time** with 200, **Moves**, **Lines** and **Money** with 300 each, and **Accounts** with 30. Keep entries inside these ranges. Before a register fills, extend the formulas, lookup ranges, validation and checks together, or begin a new reconciled period with opening balances, open jobs and outstanding bills carried forward.

For a sale between two companies, the seller records a dispatch, sale and later receipt. The buyer records a receipt of goods, purchase and later payment. Match both companies' records by the original bill or delivery number. Each company uses its own IDs and accounts.

The older numbered workbooks and specialist production forms are available for more detailed records. Choose one source for each transaction to prevent duplicate posting. See the [system design and research](../documentation.md) for the proposed Django import and controls.
