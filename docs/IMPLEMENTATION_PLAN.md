# Milestone invoicing switch, invoicing thresholds and advances: implementation plan

Status: APPROVED (2026-12-25). Release 1 in progress (prototype done, see section 9). Replaces all earlier versions.
Overview of what was built: `OVERZICHT_WIJZIGINGEN.md`; client summary: `SAMENVATTING_FACTURATIE.md`.

## 1. Goal

- Switch milestone invoicing off per sale order, without changing the shared product.
- Do not invoice small amounts (minimum) and limit open amounts (maximum).
- Settle a milestone advance correctly, also when the work costs less than the advance.

All threshold and advance comparisons are **excluding VAT**.

## 2. Modules

| Module | Place | Content |
|---|---|---|
| `wesmea_invoice_thresholds` (new) | `mnt/src/invoicing/` | minimum, maximum, their fields and checks; generic, no milestone knowledge |
| `wesmea_fish_invoicing` | `mnt/clients/fish-architecten/` | milestone switch, advances, credit banner, pills; depends on the new module |
| `wesmea_fish_project` | `mnt/clients/fish-architecten/` | release 2 only: task domain hook |

- The new module must also be available under `mnt/clients/` for Odoo.sh (user handles the copy).
- It offers a hook for "lines the minimum does not apply to"; `wesmea_fish_invoicing` returns the milestone lines.
- Out of scope: `wesmea_office_quot_paytriggers`.

## 3. Milestone billing per order

| State | When | On screen |
|---|---|---|
| Not applicable | no milestone products on the order | nothing |
| On | milestone products present, never switched off | ticked |
| Off | switched off by hand | unticked; stays off, also when milestone lines are added |

**Off means no milestone invoicing on that order**: all booked hours are billable, no milestone advance button, no pills.

- One stored field: `sale.order.wesmea_milestone_off` (default False, tracked in chatter, `copy=False`).
- No setting on quotation templates.
- Sales Managers only (view and `write()` guard). The tick is read-only; **Switch off** / **Switch on** buttons change it, so that a confirmation can be shown.
- A line is billed per milestone only if its product is flagged and the order is not switched off. Every place that reads `wesmea_milestone_billing` goes through `_wesmea_milestone_billed()`, including `_get_invoiceable_lines`, the milestone values and the next advance.
- A duplicated order starts fresh. Office Quot revisions change the same order, so the setting stays.
- Ticking the product later does not change existing order lines.

**Switching off**
- Confirmation shows the hours that become billable now.
- It asks a minimum (required, 0 or more; pre-filled when the threshold is already on) and switches the threshold on. It can be switched off afterwards.
- Open milestone advances behave as ordinary advances.
- Hours already invoiced stay linked. Tasks and milestones stay.

**Switching on again** (Sales Manager): unbilled hours on unreached milestones are blocked again, invoiced hours stay, and open advances of a milestone are milestone advances again.

## 4. When is an order "to invoice"

| Lines | Rule |
|---|---|
| Milestone lines (switch on) | a reached milestone has uninvoiced hours; no minimum |
| Other lines, threshold off | as today |
| Other lines, threshold on | amount of these lines minus open ordinary advances is **more than** the minimum |
| Other lines, threshold on, returns | the lines themselves total below zero: always "to invoice" ("Create Invoice" gives a credit note, core) |

The order is "to invoice" when one of these applies.

- **Amount of the lines** = quantity still to invoice x price after discount, excluding VAT. Quantities already on a draft invoice do not count. Core's "untaxed amount to invoice" is not used here, as it ignores drafts.
- **Open ordinary advance** = posted, and not deducted on any invoice (draft or posted).
- An advance that covers the work: not "to invoice".
- Below the minimum the status is "nothing to invoice": the order is **not** in "Orders to Invoice" nor in the "To Invoice" filter. Invoicing by hand stays possible; core shows its down payment "Create Invoice" button, as on any such order.
- A possible next advance without hours does not change the status: the button covers it.

**Indicator on the sale order** (threshold on): "Amount to be invoiced but lower than limit: <amount> EUR".
- Shown when the other lines have a positive amount that does not pass the minimum.
- <amount> is the amount of these lines (excl. VAT, order currency). When an open ordinary advance is subtracted, it adds "(open advance: <amount>)".
- An unused advance with no work left has no indicator: see the "open advance" list column.

**Closed for invoicing** (core "Close Invoicing", Actions menu; reopened by a Sales Manager):
- The order status is core's "Fully Invoiced"; not overridden.
- Milestone pills are unchanged: a red pill records what was never invoiced.
- The "lower than limit" indicator and the next advance button are hidden.
- Release 2: its uninvoiced amounts no longer count towards the maximum; unpaid invoices still do.
- Reopening restores all of this.

## 5. Threshold settings

- Per order: switch, minimum (required when on, 0 or more); release 2: maximum (optional, above 0 and at least the minimum) and action.
- Quotation templates carry the same settings; they are copied when the order is created from the template. Changing a template later changes no order.
- A duplicated order keeps the threshold settings of its source.
- Sales Managers only (view, and a guard on both creation and change; copying from a template and duplicating an order are allowed for everyone).
- No maximum (creditworthy client) means time reporting is never stopped.

## 6. Advances

### 6.1 Creating
- "Create Invoice + Next Advance" is shown whenever a next advance is possible, also when a reached milestone has no hours. Then only the advance is created, without core's "nothing to invoice" error.
- Next advance = first milestone with a value after the highest reached one, without advance yet. Amount editable in the wizard.
- The milestone is shown read-only on the advance invoice and its credit note.

### 6.2 Deducting a milestone advance
- Deducted **only by an invoice that contains hours of that milestone**, before other advances. If one invoice holds several such milestones and cannot cover all their advances: lowest milestone first.
- **Invoice amount** = the invoice lines before any advance deduction, excl. VAT. An advance is **settled** when it is deducted on a posted invoice or credited by a posted credit note.
- Invoice amount at least the advance: deducted in full.
- Invoice amount smaller: **not** deducted (never partly); the hours are invoiced; a To-Do and a chatter message are created.
- To-Do for the salesperson, else the sales team leader (neither: chatter message only). Closed when the advance is settled; removed when the draft invoice that caused it is deleted or cancelled.
- The advance can still be deducted by a later invoice with late hours of the same milestone; otherwise it is credited (6.3, or core "Credit Note" on the advance invoice).

**Negative VAT rate** (mixed rates on one order; all advances, also ordinary ones)
- Core splits an advance over the VAT rates of the whole order, so deducting it can give a negative base on one rate (problem for the Intervat grids when the period total of that rate is negative).
- The draft invoice is made with the deduction, and a warning banner asks: "Subtracting the DP results in <amount> for <tax rate>. Keep this deduction, or credit the DP separately."
- Button **Credit DP separately** (invoicing rights): removes the deduction lines of the advance(s) from the draft and creates the draft credit note for each full advance. Doing nothing keeps the deduction; the banner stays while the invoice is draft.
- A milestone advance larger than the invoice is still not deducted, without question (rule above).

### 6.3 Banner "credit the advance"
- On a customer invoice (draft or posted) that has hours of a reached milestone, is smaller than that milestone's posted advance (excl. VAT), while the advance is neither deducted nor credited **and** the milestone has no other hours left to invoice.
- Text: "The invoice for <milestone name, bold> is less than the down payment on invoice <number, link> (<advance total> incl. VAT). On the next line the link "Credit <advance number>" (full credit note). The link needs invoicing rights; it makes the draft credit note and opens it. Several advances: the lowest milestone first.
- **No note lines on the invoice** (decided 2026-12-26): a confirmed invoice cannot get new lines, so the result would depend on the order of clicking. The credit note itself refers to the advance. Hence no changes to the printout or the e-invoice.
- Nothing is automatic. Deleting the draft credit note brings the banner back.

### 6.4 Ordinary advances (made by hand, or after switching off)
Core behaviour, also when that gives a credit note (negative VAT rate: see 6.2). On orders with milestone billing on, advances are deducted regardless of the wizard option, as today.

## 7. Other changes

- One invoice per order: consolidated billing disabled in the wizard.
- Draft invoices: core's wizard warning only; no own banner.
- Hours are on normal invoices; the CN from the button carries no hours. When core turns a whole invoice into one credit note (negative total: ordinary advance or returns), core links no hours to it. We add that link (extend `_wesmea_link_credited_timesheets`, today milestone lines only, to all lines).
- Each timesheet line shows the invoice that bills it (core `reinvoice_move_id`; button on the invoice and on the timesheet line).
- Sale order list, optional hidden columns: milestone billing, threshold on, open advance; release 2: max reached.
- No upgrade script (no production orders).

**Milestone pills** on the sale order (computed HTML, `compute_sudo`, with tooltip), only while milestone billing is on:

| Pill | Meaning |
|---|---|
| Grey | not reached |
| Red | reached, and there is something to invoice that is not yet on a posted invoice (open hours or a draft invoice) |
| Yellow | nothing left to invoice, but an invoice is not fully paid, or the advance is not yet deducted or credited |
| Green | nothing left to invoice or settle, and all fully paid |

## 8. Maximum (release 2)

- Exposure = unpaid posted invoices (excl. VAT, pro rata of the open amount) - open posted credit notes (same way) + not yet invoiced (all lines except advances) - open posted advances.
- Reached when exposure is at least the maximum; cleared when below. Daily cron.
- Modes: **Automatic** (default), **Blocked** and **Released** (both manual, with reason, Sales Manager; the cron leaves them alone). Switching the threshold off lifts any block.
- Actions: **activity** (default: To-Do for the salesperson, else the sales team leader, else a logged warning; no duplicates; closed when cleared), **warning**, **lock**.
- Lock works on the timesheet's order line. Old entries stay editable; sudo and imports are exempt.
- Order form: fields, exposure, warning bar. Task picker in timesheets: ⛔ / ⚠ prefix before the task name.
- `wesmea_fish_project`: chainable hook for the task domain (domain unchanged; not used yet).

## 9. Releases

**Release 1**
1. Prototype first: does a core credit note restore the advance correctly, with the advance paid, partly paid and unpaid, with VAT and with mixed VAT rates (no VAT group may turn negative on deduction)? It is written as tests that the user runs. Stop and report if not.
   **Done 2026-12-25:** a core credit note settles the advance in all three cases; deleting or cancelling the draft one restores it. "Credited" must be checked on the posted credit note, not `payment_state` (only an unpaid advance becomes `reversed`). The paid amount is readable while the credit note is draft. Mixed VAT rates give a negative rate on deduction: handled in 6.2.
2. New module: switch, minimum, template settings, status rule, indicator, list column.
3. Fish: milestone switch and dialog, advance rules, credit banner, one invoice per order, hour linking, pills, list columns.
   Built in three parts, each tested before the next: **3a** switch, pills, list column, threshold hooks (built 2026-12-25, tested); **3b** advance deduction rules, To-Do, next advance without hours, one invoice per order, hidden on closed orders, milestone on advance and credit note (built 2026-12-26, to test); **3c** credit banner, negative VAT banner, hour linking (built 2026-12-26, note lines dropped the same day, to test).

**Release 2**: section 8. Built 2026-12-26, to test. Filled in while building: draft invoices count towards
the exposure, "in payment" counts as paid, Blocked/Released need a reason and Blocked works without a maximum.

**Added 2026-12-26 (built, to test):** the maximum applies only when milestone invoicing is off; the flag is
also refreshed when time is booked and when a payment status changes; the order shows the down payment needed.
Optional "Create Draft Invoice": one draft of all that is to invoice each time the maximum becomes reached,
waiting while the order has drafts; nothing left gives a To-Do, a net amount of zero or less only a note.

Each release: tests, `nl.po` / `fr.po` / `.pot` for new strings, access rights, module `CLAUDE.md`, version bump.

## 10. Tests (release 1)

New, `wesmea_invoice_thresholds`:
- below / equal / above minimum; threshold off unchanged
- a draft invoice does not count again after new small hours
- open ordinary advance subtracted; advance larger than the work: not "to invoice"; returns: "to invoice"
- order below the minimum is not in "Orders to Invoice"
- minimum required and 0 or more; template copy, also by a salesperson; later template change ignored; duplicate keeps settings
- sales user cannot change settings or set them at creation, Sales Manager can
- indicator: shown below the minimum and when covered by an advance, hidden above it and with threshold off
- closed order: no indicator, no next advance button, pills unchanged; reopening restores

New, `wesmea_fish_invoicing` (advances posted):
- switch off: all hours billable, minimum asked, threshold on, advance ordinary; adding lines keeps it off; duplicate starts fresh; sales user refused
- switch on again blocks unreached hours and restores milestone advances
- milestone line "to invoice" below the minimum
- advance deducted only by an invoice with hours of its milestone; not deducted when larger than the invoice
- To-Do created, closed on settlement, removed with its draft invoice
- next advance without hours creates only the advance
- banner: full draft credit note from the draft and from the posted invoice, nothing added to the invoice, back after deleting the credit note, rights, hidden while the milestone still has hours and on documents without hours of the milestone
- ordinary advance follows core
- negative VAT rate: banner with amount and rate; button removes the deduction and creates the credit note; no banner otherwise
- hours linked on a credit note from a non-milestone line
- consolidated billing off
- pills: grey, red (open or late hours, draft invoice), yellow (posted unpaid, open advance), green, none when switched off

Existing: no assertion expected to break (read, not run). One comment in `test_invoice_with_next_advance` becomes obsolete. `common.py` needs no change.

Release 2 adds tests for exposure (including open credit notes and closed orders), modes, actions, lock and access.

## 11. Known limits (accepted)

- A milestone invoice includes other lines, even below the minimum.
- A new ordered-policy order counts its full value towards the maximum.
- Reached milestone without hours and nothing to invoice: credit from the advance invoice with core "Credit Note".
- Reminders, Peppol, portal and QR ask the full invoice amount; an overpayment is refunded through the credit note.
- Deleting a draft invoice does not delete the credit note made from its banner.
- Hours on a task without milestone are never billable while milestone billing is on.

## 12. To report to Odoo (not patched)

From reading the code, not reproduced:

1. A posted credit note on an advance that is reset to draft and then deleted leaves the advance line at 0. Workaround: cancel it before deleting.
2. An invoice with a negative total becomes a credit note without its timesheets linked. They are then linked to the next invoice, and invoicing by period can bill them again. Covered for us by the hour linking (section 7).
