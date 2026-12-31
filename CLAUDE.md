# wesmea_invoice_thresholds

> Knowledge file for Claude. Keep it short and current. Facts that are obvious
> from reading the code do not belong here; decisions, reasons, and
> cross-module relations do.

## Purpose
Threshold invoicing per sale order: a minimum before it is "To Invoice" and an optional maximum open
amount. Generic, no milestone knowledge. Full design (also the fish part):
`docs/IMPLEMENTATION_PLAN.md`. What was built: `docs/OVERZICHT_WIJZIGINGEN.md` (technical) and
`docs/SAMENVATTING_FACTURATIE.md` (Dutch, for the client): update both when behaviour changes, and
`docs/SAMENVATTING_FACTURATIE.html`, the hand-made copy of the client summary for pasting into mail (inline
styles and tables only, so mail programs keep the layout).

## Current behaviour / UX decisions
- Compared excluding VAT, strictly "more than" the minimum, after subtracting posted down payments that
  are not deducted on any invoice (draft invoices already count as deducted).
- Only `invoice_status` changes ("no" below the minimum). Invoicing by hand stays possible: the
  threshold must never block. Negative line total (returns) stays "to invoice".
- Closed-for-invoicing orders: core status untouched, no indicator.
- Settings are copied from the quotation template when it is chosen; editing a template changes no order.
  Sales Managers only (view + create/write guard); duplicating and template copy work for everyone.

- **Maximum** (2.0.0, `models/sale_order_max.py`): exposure excl. VAT = unpaid posted invoices/credit
  notes (pro rata; "in payment" counts as paid) + lines to invoice + drafts - open advances. Drafts count
  (else making a draft would unblock); a draft advance does not. Closed order: only the unpaid part.
  Reached = at least the maximum. Modes auto / blocked (works without maximum) / released, the two manual
  ones need a reason; switching the threshold off resets to auto. Actions: To-Do (own activity type),
  warning, lock.
- The reached flag is stored and refreshed on a change of order settings or state, on timesheet
  create/write/unlink and on a payment status change (2.1.0, user decision: a paid down payment is the way to
  unlock), plus the daily cron. Notice shows the down payment needed (incl. VAT, ratio of the order).
  Since 2.2.3 (user decision) also on order line changes and on deleting a draft invoice; the cron stays for
  the draft invoices and as safety net. Line changes hook the computes (`_compute_amount`,
  `_compute_qty_to_invoice`), not `write`: stock and timesheet quantities never pass `write`. Draft invoice
  edits and cancel already go through `_compute_payment_state`.
- Lock: only new timesheets and moving one onto a locked order; old entries stay editable (hours too);
  sudo and imports exempt. Picker prefix on the task name only with context
  `hr_timesheet_display_remaining_hours`.

- **Which orders** (2.2.0, user decision): hook `_wesmea_max_applies`; `wesmea_invoice_milestone` allows a
  maximum only when milestone invoicing is off (or there are no milestone products). Down payments per
  milestone for a reached maximum were studied and rejected as too complex.
- **Draft invoice** (2.2.0, `wesmea_max_invoice`, all three actions): one normal draft of everything to
  invoice each time the maximum becomes reached (or the switch / "Automatic" is set while reached), never
  for a manual block. Waits (`..._pending`, chatter note once) while the order has any draft invoice or
  credit note. Deleting the created draft does not recreate it. Nothing left: To-Do. Net amount zero or
  negative: note only, never an automatic credit note.

## Cross-module relations & gotchas
- The invoice is made by the cron (`_trigger`), not in the time booking: an accounting error must not
  refuse hours.
- The daily refresh removes the maximum To-Do of Warning/Lock orders only when the action is changed, so the
  "nothing left to invoice" To-Do survives.
- Depends on `sale_timesheet` (order line of a timesheet).
- The max fields have their own compute: sharing the minimum's would recompute the minimum of existing
  orders on upgrade.
- `_wesmea_max_triggers` lets a module add fields that change whether the maximum applies.
- The refresh is deferred to a `cr.precommit` hook (`_wesmea_schedule_max_update`): never write the order
  inside `_compute_payment_state`. Tests need `self.env.cr.flush()` before checking the flag.
- Selection labels (module constants) and the activity type name are added to the po files by hand:
  `build_po.py` misses them.
- Hooks for `wesmea_invoice_milestone`: `_wesmea_threshold_exempt_lines` (milestone lines) and
  `_wesmea_threshold_advance_lines` (exclude milestone advances). The "Open Down Payment" field uses
  `_wesmea_open_advance_lines` (all open ones), not the hook.
- Amounts use `qty_to_invoice` + the tax engine, not core `untaxed_amount_to_invoice` (ignores drafts).
- Fields are `copy=False`; `copy()` writes them back with sudo, so sales users can duplicate without a
  context flag they could forge.
- Added as a submodule in `mnt/clients/fish-architecten` for Odoo.sh: edit under `mnt/src/` only.
- Tests passed 2026-12-25 (17 tests, ee20 test script) and the minimum was tested by hand by the user.
  nl/fr are filled; "advance" is "voorschot" (as in the milestone module) / "acompte".

- Tests: the `TestSaleCommon` user may not create projects, so create projects and tasks with `sudo()`.
- Precompute trap: fields sharing one compute are left empty on `create()` when any of them is given. So
  `wesmea_max_action` has its own compute (it was empty for orders created with only a maximum: no To-Do).
  `wesmea_threshold_active` / `_min` still share one.

## User manual
`user_manual/facturatie_minimum_en_maximum.md` (read through `wesmea_mcp_user_support`, no dependency). Describes this module
only, so the milestone rule of `wesmea_invoice_milestone` is not in it. It repeats the open amount formula, the modes, the
actions and the error texts: when one changed, correct it and set `documented_version` at every bump.

## Task log
- 2026-12-31 | Milestone invoicing is its own module | modules: wesmea_invoice_thresholds (notes only),
  wesmea_invoice_milestone (new, see there) | what: the user of the hooks is now `wesmea_invoice_milestone`
  (before: `wesmea_fish_invoicing`); no code change | version: unchanged
- 2026-12-31 | Test run confirms the maximum fixes | modules: wesmea_invoice_thresholds (notes only) | what:
  the empty-action fix and the immediate update (entries below) passed in the full ee test run | version: unchanged
- 2026-12-30 | Article corrected: lock, reset, draft invoice | modules: wesmea_invoice_thresholds (20.0.2.2.5), wesmea_office_quot
  (20.0.6.22.5), wesmea_office_google (20.0.1.7.32), wesmea_office_quot_odoo_sign (20.0.3.1.4) | what: this module: the article
  now says imports and system processes pass the lock, moving time onto a locked order is refused, switching the threshold off
  resets the mode, the draft invoice follows shortly after; from code; no code, no strings | version: 20.0.2.2.4 -> 20.0.2.2.5
- 2026-12-30 | User manual step 6a | modules: wesmea_invoice_thresholds (the other modules of this step: see
  wesmea_mcp_user_support) | what: the article above; from code and nl.po, not checked on screen; no code, no strings
  (unverified: not loaded) | version: 20.0.2.2.3 -> 20.0.2.2.4
- 2026-12-26 | Maximum updated immediately | modules: wesmea_invoice_thresholds | what: new
  `models/sale_order_line.py`, `account.move.unlink`, 2 tests added; not installed or tested | version:
  20.0.2.2.2 -> 20.0.2.2.3
- 2026-12-26 | Empty action on created orders | modules: wesmea_invoice_thresholds | what: own compute for
  `wesmea_max_action`, assertion added; existing orders with an empty action are not repaired; not re-run |
  version: unchanged 20.0.2.2.2 (found by the test script)
- 2026-12-26 | Test log fixes | modules: wesmea_invoice_thresholds (test only) | what: `sudo()` for project and
  task (4 `AccessError`), diagnostic message on the To-Do assert; not re-run | version: unchanged 20.0.2.2.2
- 2026-12-26 | Overview and client summary | modules: wesmea_invoice_thresholds (docs only),
  wesmea_fish_invoicing (French, 20.0.1.8.1, see there) | what: new `docs/OVERZICHT_WIJZIGINGEN.md`, client
  summary rewritten | version: unchanged 20.0.2.2.2
- 2026-12-26 | Reason on the automatic draft invoice | modules: wesmea_invoice_thresholds | what: chatter note
  on the invoice itself (order, open amount, maximum), next to the existing note on the order; assertion added
  to the draft test; nl/fr/pot; not installed or tested | version: 20.0.2.2.1 -> 20.0.2.2.2
- 2026-12-26 | Clearer maximum banner | modules: wesmea_invoice_thresholds | what: the sentence on the amount
  still needed read as if down payments existed; it now says it has to be paid (open invoices or a down
  payment); nl/fr/pot; not installed or tested | version: 20.0.2.2.0 -> 20.0.2.2.1
- 2026-12-26 | Maximum only without milestone invoicing, optional draft invoice | modules:
  wesmea_invoice_thresholds, wesmea_fish_invoicing (20.0.1.8.0, see there) | what: new switch, two hooks,
  exposure-quantity hook removed (2.1.0 "all hours" withdrawn); 4 tests added; nl/fr/pot; only
  syntax-checked, not installed or tested | version: 20.0.2.1.0 -> 20.0.2.2.0
- 2026-12-26 | Maximum: all hours, immediate refresh, down payment needed | modules: wesmea_invoice_thresholds,
  wesmea_fish_invoicing (20.0.1.7.0, see there) | what: hook, refresh on time booking and payment, notice with
  down payment needed; 2 tests added; nl/fr/pot; only syntax-checked, not installed or tested | version:
  20.0.2.0.0 -> 20.0.2.1.0
- 2026-12-26 | Release 2: invoicing maximum | modules: wesmea_invoice_thresholds, wesmea_fish_project
  (20.0.3.6.3, task domain hook) | what: maximum, modes, actions, cron, lock, task picker prefix, template
  settings; new `tests/test_invoice_maximum.py`, existing tests unchanged; nl/fr/pot; only syntax-checked,
  not installed or tested | version: 20.0.1.0.1 -> 20.0.2.0.0
- 2026-12-26 | 3c changed to a banner, note lines dropped | modules: wesmea_invoice_thresholds (plan doc and
  notes only), wesmea_fish_invoicing (20.0.1.5.0, see there) | what: plan 6.2, 6.3, 9, 10, 11 updated |
  version: unchanged 20.0.1.0.1
- 2026-12-26 | Plan progress: 3c built | modules: wesmea_invoice_thresholds (plan doc only),
  wesmea_fish_invoicing (step 3c, 20.0.1.4.0, see there) | what: progress note in the plan | version:
  unchanged 20.0.1.0.1
- 2026-12-26 | Plan progress: 3a tested, 3b built | modules: wesmea_invoice_thresholds (plan doc only),
  wesmea_fish_invoicing (step 3b, see there) | what: progress notes in the plan | version: unchanged
  20.0.1.0.1 (fish 20.0.1.3.0)
- 2026-12-25 | Split of the open advance lines for the fish hooks | modules: wesmea_invoice_thresholds,
  wesmea_fish_invoicing (step 3a, see there) | what: new `_wesmea_open_advance_lines`; no new strings; not
  run | version: 20.0.1.0.0 -> 20.0.1.0.1
- 2026-12-25 | Release 1 step 2 verified | modules: wesmea_invoice_thresholds (notes only) | what: test log
  clean (no warnings or errors from this module), manual test ok | version: unchanged 20.0.1.0.0
- 2026-12-25 | Threshold invoicing, release 1 | modules: wesmea_invoice_thresholds (new),
  wesmea_fish_invoicing (tests + notes only) | what: switch, minimum, template copy, status rule,
  indicator, list columns, tests `tests/test_invoice_thresholds.py`; decision: on a negative VAT rate the
  draft invoice asks whether to credit the advance separately (fish, not built); prototype test now
  records the core behaviour; not installed or run | version: 20.0.1.0.0
