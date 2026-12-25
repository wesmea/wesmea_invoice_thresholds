# wesmea_invoice_thresholds

> Knowledge file for Claude. Keep it short and current. Facts that are obvious
> from reading the code do not belong here; decisions, reasons, and
> cross-module relations do.

## Purpose
Threshold invoicing per sale order: only "To Invoice" above a minimum amount. Generic, no milestone
knowledge. Full design (also the fish part and release 2, the maximum): `docs/IMPLEMENTATION_PLAN.md`
(`docs/SAMENVATTING_KLANT.md` is outdated).

## Current behaviour / UX decisions
- Compared excluding VAT, strictly "more than" the minimum, after subtracting posted down payments that
  are not deducted on any invoice (draft invoices already count as deducted).
- Only `invoice_status` changes ("no" below the minimum). Invoicing by hand stays possible: the
  threshold must never block. Negative line total (returns) stays "to invoice".
- Closed-for-invoicing orders: core status untouched, no indicator.
- Settings are copied from the quotation template when it is chosen; editing a template changes no order.
  Sales Managers only (view + create/write guard); duplicating and template copy work for everyone.

## Cross-module relations & gotchas
- Hooks for `wesmea_fish_invoicing`: `_wesmea_threshold_exempt_lines` (milestone lines) and
  `_wesmea_threshold_advance_lines` (exclude milestone advances). The "Open Down Payment" field uses
  `_wesmea_open_advance_lines` (all open ones), not the hook.
- Amounts use `qty_to_invoice` + the tax engine, not core `untaxed_amount_to_invoice` (ignores drafts).
- Fields are `copy=False`; `copy()` writes them back with sudo, so sales users can duplicate without a
  context flag they could forge.
- Must also be copied to `mnt/clients/` for Odoo.sh (done by the user).
- Tests passed 2026-12-25 (17 tests, ee20 test script) and the minimum was tested by hand by the user.
  nl/fr are filled; "advance" is "voorschot" (as in the fish module) / "acompte".

## Task log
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
