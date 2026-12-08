# Reconciliation, 2026-09

Both bridges close to the cent: every difference below has a reason.

## 1. CRM to payment processor

| | Count | € |
|---|---:|---:|
| **CRM payments, 2026-09** | | **65,904.05** |
| In the CRM, not in the processor | 2 | -30.67 |
| In the processor, not in the CRM | 2 | +45.00 |
| Amount differs | 2 | -20.00 |
| Recorded twice in the CRM | 1 | -100.00 |
| Next or previous month in Lisbon time | 1 | +40.00 |
| **Processor charges in its export** | | **65,838.38** |
| Unexplained (closes) | | 0.00 |

## 2. Payment processor to bank

| | Count | € |
|---|---:|---:|
| **Processor net, after fees and refunds** | | **64,499.26** |
| Not paid out yet | 75 | -3,590.46 |
| Payout not in the bank statement | 1 | -2,608.61 |
| Bank line with no matching payout | 1 | -7.50 |
| Payout amount differs from the bank | 1 | -15.00 |
| **Bank statement** | | **58,277.69** |
| Unexplained (closes) | | 0.00 |

## To look at (12)

Every difference except payments not paid out yet, plus refunds the CRM still counts.

| Reason | Reference | € | Note |
|---|---|---:|---|
| In the CRM, not in the processor | R0220 | -20.00 |  |
| Recorded twice in the CRM | R9001 | -100.00 | same charge as R0396 |
| In the CRM, not in the processor | R0533 | -10.67 |  |
| Amount differs | ch_0764 | -10.00 | CRM 160.00, processor 150.00 |
| Amount differs | ch_0596 | -10.00 | CRM 35.77, processor 25.77 |
| In the processor, not in the CRM | ch_0131 | +10.00 |  |
| In the processor, not in the CRM | ch_0959 | +35.00 |  |
| Next or previous month in Lisbon time | ch_late | +40.00 | 2026-10-01 in Lisbon |
| Bank line with no matching payout | bank line 28 | -7.50 | MONTHLY ACCOUNT FEE |
| Payout not in the bank statement | po_0914 | -2,608.61 |  |
| Payout amount differs from the bank | po_0920 | -15.00 | expected 1718.57, bank 1703.57 |
| Refunded, still counted in the CRM | R0469 | -100.00 | refund re_0001 of ch_0159 |
