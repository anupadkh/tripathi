# Operating plan for foam, PE foam, sofas, and mattresses

## LaTeX desk manual and forms

| Workflow | Instructions | Blank sheets | Worked case |
|---|---|---|---|
| Paper | [Manual](latex/manual.pdf) | [16 forms](latex/forms.pdf) | [Completed forms](latex/example.pdf) |
| Proposed UI | [Database guide](latex/manual_db.pdf) | [16 layouts](latex/forms_db.pdf) | [Saved values](latex/example_db.pdf) |

Compare the same page in each set of forms. P04 and UI04 cover the same receipt. The guides use the same numbers. The [original Excel guide](latex/excel_reference.tex) retains the earlier workbook examples.

Each PDF has a matching .tex source. Print the blank sheets or edit a copy by replacing `\entry{}` with `\entry{J01}`. Run `tectonic plan/latex/forms.tex` from the project root, substituting the desired filename. The first build needs internet access for TeX packages. These documents do not calculate or sync values.

Foam, PE Foam, Sofa and Mattress each keep their own company records. Start with the [one-page staff guide](excel-file-templates/Word/Workflow.docx) or the [step-by-step workflow and examples](excel-file-templates/workflow.md). The [system design](documentation.md) explains how to connect these records to Django.

For live entry, save a separate copy of the [blank register](excel-file-templates/Blank%20register.xlsx) in each company folder. Record sales between companies in both sets of books using the same external reference.

| Plan | Covers |
|---|---|
| [Foam](foam.md) | Batch production, cutting, grade, yield, and offcuts |
| [PE foam](pe-foam.md) | Roll production, conversion, quality, and scrap |
| [Sofas](sofa.md) | Work orders, materials, labour, and delivery |
| [Mattresses](mattress.md) | Product recipes, assembly, inspection, and warranty |
| [Workers](workers.md) | Worker records, attendance, work allocation, and payroll |
| [Stores and stock](stores-and-stock.md) | Purchases, receipts, issues, transfers, counts, and dispatch |
| [Bank, expenses, and petty cash](bank-expenses-and-petty-cash.md) | Accounts, cashbooks, vouchers, approvals, and reconciliation |

## Rollout

1. **Set up master records.** List entities, cost centres, bank accounts, cashboxes, stores, items, workers, suppliers, and customers. Assign an owner to each register. Confirm units of measure and choose a cutover date.
2. **Establish opening balances.** Count stock by location and lot, count each cashbox, reconcile bank accounts to statements, and list open supplier and customer items. Record the source and approval for each opening balance.
3. **Pilot one store, one line, and one cashbox.** Run a purchase receipt, material issue, production receipt, sale, bank receipt, petty expense, and cash count. Compare records to the physical stock and supporting documents before expanding.
4. **Bring in the other lines.** Configure their product variants, recipes, batch or order records, and stock units. Train supervisors, storekeepers, and accounts staff on their daily entries and sign-offs.
5. **Close the first month.** Resolve stock, bank, cash, payroll, and receivables exceptions. Review yield, stock variance, unpaid suppliers, overdue customers, and cost by line. Record who owns each follow-up and its due date.

## Fit with the existing invoice app

Reuse customers, invoices, invoice items, payments, and terms. Keep the detailed invoice rows as the source for the grouped print bill. Add links from dispatch to invoice items and from customer payments to the receiving bank account or cashbox. Capture inventory through posted stock movements when goods move, and use the invoice and payment records to track what the customer owes and pays.

Add workers, stores, stock movements, production orders, and cash or bank vouchers as separate records. Keep new operational menus alongside billing. Assign document numbers and store the business date, entry time, operator, and approval for posted records. Keep one underlying date value and display BS and AD where staff need both.

Before rollout, confirm who owns stock at each physical location, how existing balances will be brought in, who signs off on adjustments, and which accounting system will hold the general ledger.
