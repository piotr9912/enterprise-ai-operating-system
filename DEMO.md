# A two-minute walkthrough for an operations lead

## 0:00–0:25 · Start with the discrepancy

“Orion Design invoiced PLN 9,840. Our payment graph shows PLN 8,000. I want to identify the missing PLN 1,840 and give the next reviewer a reproducible record.”

Open **Dokument**. Compare the preview with the extracted gross amount and the source line. Open **Powiązania**. Point to TX-103 and ACC-89.

## 0:25–0:50 · Separate the two numbers

“The department is also PLN 10,000 over its June cost plan. That comes from the budget workbook. We cannot attribute that variance to this invoice.”

Show **Budżet** and the source rows. Open **Procedury** and inspect the AP-02 excerpt.

## 0:50–1:15 · Demonstrate the decision boundary

Click **Uruchom analizę**. Compare R1 and R2 with the proposed handover. Explain why the case is P2. Enter a rationale and approve the note. Open the JSON report and the exported invoice row.

“The system recorded my decision. No money moved.”

## 1:15–1:45 · Show a different route

Choose **Nowa analiza**, then **Lumen Studio**. Turn on the simulated failure. Click **Sprawdź dane** and run the analysis. Refresh the browser and retry. Open the evidence for ACC-77.

“The invoice balances, yet two suppliers share a receiving account. That sends the case to vendor controls. We need to verify the arrangement before drawing conclusions.”

## 1:45–2:00 · Show a blocked input

Select the erroneous Orion invoice. The declared gross is PLN 100 too high. Show the validation message. No new run is created for the invalid document.

## Questions to ask a customer

- Which identifier is stable across the vendor master, invoice register and payment system?
- Which shared accounts are approved and how is that approval documented?
- Who may approve a note and what must be retained for later review?
