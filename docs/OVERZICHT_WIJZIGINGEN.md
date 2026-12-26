# Overview of changes: invoicing thresholds and fish invoicing

State on 2026-12-26. Design and rationale: `IMPLEMENTATION_PLAN.md`. Client summary (Dutch):
`SAMENVATTING_FACTURATIE.md`.

| Module | Place | Version | What it is |
|---|---|---|---|
| `wesmea_invoice_thresholds` | `mnt/src/invoicing/` | new, 20.0.2.2.2 | generic minimum and maximum per sales order |
| `wesmea_fish_invoicing` | `mnt/clients/fish-architecten/` | 20.0.1.1.4 to 20.0.1.8.1 | milestone invoicing, advances; depends on the module above |

Related: `wesmea_fish_project` 20.0.3.6.3 (hook on the task domain, no visible change) and
`wesmea_sale_postcalculation` 20.0.2.6.0 (reference column in the invoicing overview).

## 1. wesmea_invoice_thresholds

### Settings (sales order and quotation template)

Sales Managers only; others read. Copied from the template when the order is created; duplicating keeps them.

| Field | Meaning |
|---|---|
| Threshold Invoicing | switches the rules on for this order |
| Minimum to Invoice | 0 or more |
| Maximum Open Amount | empty, or above 0 and at least the minimum |
| When the Maximum is Reached | Activity (default), Warning, Lock Time Registration |
| Create Draft Invoice | make a draft invoice when the maximum is reached |
| Maximum Control (order only) | Automatic, Blocked, Released; the last two need a Reason |

### Minimum

- The order is "To Invoice" only when the amount to invoice, excl. VAT and minus open down payments, is
  **more than** the minimum. A negative amount (returns) stays "To Invoice".
- Below it the order shows "Amount to be invoiced but lower than limit". Invoicing by hand stays possible.

### Maximum

- Open amount = unpaid posted invoices and credit notes + draft invoices + work not invoiced - open down
  payments, excl. VAT. Reached when it is at least the maximum. A closed order only counts what is unpaid.
- Refreshed when order lines (delivered quantity, price, discount, taxes) or booked time change, when a payment
  status changes, when a draft invoice is deleted, when the order settings change and, as a safety net, by the
  daily cron "Sales: Update invoicing maximum".
- Red banner on the order, with the amount incl. VAT that still has to be paid to get below the maximum.

| Action | Effect |
|---|---|
| Activity | To-Do for the salesperson, else the team leader |
| Warning | ⚠ before the task name in the timesheet task picker |
| Lock | ⛔ in the picker; no new time entries; existing ones stay editable; sudo and imports exempt |

### Draft invoice

- One normal draft of everything to invoice, each time the maximum becomes reached. Never for a manual block.
- Chatter note on the order and on the invoice (order, open amount, maximum).
- Waits while the order has draft invoices (noted once). Nothing left to invoice: To-Do. Net amount zero or
  less: note only.

### Hooks for other modules
`_wesmea_threshold_exempt_lines`, `_wesmea_threshold_advance_lines`, `_wesmea_max_applies`,
`_wesmea_max_triggers`.

## 2. wesmea_fish_invoicing

### Milestone invoicing per order
- Sales Managers can switch it off per order (dialog: hours that become billable, minimum) and on again.
  Off = all booked hours billable, no milestone advance, no pills, threshold invoicing switched on. The
  shared product is not changed.
- One coloured pill per milestone: grey not reached, red something to invoice, yellow unpaid or advance not
  settled, green done.

### Advances
- A milestone advance is deducted only by an invoice with hours of that milestone that is at least as large,
  in full or not at all; several: lowest milestone first. Down payments made by hand follow core.
- Not deducted: chatter note and To-Do with a link to the advance invoice.
- Invoice smaller than the advance and no hours left: banner with a link that makes the full draft credit
  note. No note lines on the invoice.
- A deduction that gives a negative base on a VAT rate: banner and button "Credit DP separately".
- "Create Invoice + Next Advance" also works when a reached milestone has no hours (advance only).

### Invoices
- The reference gets the milestone name(s), so the customer sees why the invoice was made.
- One invoice per sales order: consolidated billing is off.
- Hours are also linked when a whole invoice turns into a credit note.

### Maximum
Applies only to orders that are not invoiced per milestone (also not to the other lines of a mixed order).

### Translations
Dutch and French are complete (French since 1.8.1).

## 3. Tests and status

| Module | Test files |
|---|---|
| thresholds | `test_invoice_thresholds.py`, `test_invoice_maximum.py` |
| fish | `test_milestone_invoicing.py`, `test_next_advance.py`, `test_milestone_switch.py`, `test_advance_deduction.py`, `test_credit_advance.py`, `test_advance_credit_prototype.py`, `test_invoice_reference.py`, `test_maximum_scope.py` |

| Part | Status |
|---|---|
| Minimum | tests passed (release 1), tested by hand |
| Milestone switch and pills | tested by hand |
| Advance deduction | partly checked by hand on real data |
| Credit banner | layout reviewed by hand |
| Maximum, draft invoice, reference, French | **not yet tested**; automated tests not run |

## 4. Deployment
- Upgrade: `odoo-bin -c <config> -d <database> -u wesmea_invoice_thresholds,wesmea_fish_invoicing --i18n-overwrite --stop-after-init`
- No upgrade script (no production orders yet).
- Odoo.sh: update the submodule copy of `wesmea_invoice_thresholds` in `mnt/clients/fish-architecten` first.

## 5. Known limits
- Hours on a task without a milestone are never billable while the order is invoiced per milestone.
- An advance of a reached milestone without billable hours is not deducted by itself and gets no To-Do or
  banner: use core "Credit Note" on the advance invoice.
- Reminders, Peppol, portal and QR code ask the full invoice amount.
- Deleting a draft invoice keeps the credit note made from its banner; deleting an automatic draft invoice
  does not create it again until the maximum is reached anew.
