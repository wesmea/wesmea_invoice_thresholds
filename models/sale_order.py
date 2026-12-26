"""Threshold invoicing: an order is only "to invoice" above a minimum amount.

All comparisons exclude VAT. Only the order's invoice status (and so the
"To Invoice" lists and the button) changes: invoicing by hand stays possible.

Hooks for modules with other rules on the same order:
* ``_wesmea_threshold_exempt_lines``: lines the minimum does not apply to;
* ``_wesmea_threshold_advance_lines``: down payments that are subtracted.
"""
import logging

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import float_is_zero

_logger = logging.getLogger(__name__)

# Settings a quotation template carries: copied to the order and kept on duplication.
TEMPLATE_FIELDS = (
    "wesmea_threshold_active", "wesmea_threshold_min",
    "wesmea_threshold_max", "wesmea_max_action", "wesmea_max_invoice",
)
# Decisions about one order, and the stored state of the maximum.
ORDER_FIELDS = (
    "wesmea_max_mode", "wesmea_max_reason", "wesmea_max_reached",
    "wesmea_max_invoice_pending", "wesmea_max_invoice_noted",
)
THRESHOLD_FIELDS = TEMPLATE_FIELDS + ORDER_FIELDS
# What an order without template has when nobody chose anything.
FIELD_DEFAULTS = {"wesmea_max_action": "activity", "wesmea_max_mode": "auto"}

# Everything the amounts depend on.
AMOUNT_DEPENDS = (
    "order_line.qty_to_invoice",
    "order_line.price_unit",
    "order_line.discount",
    "order_line.tax_ids",
    "order_line.invoice_lines.parent_state",
)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    wesmea_threshold_active = fields.Boolean(
        string="Threshold Invoicing",
        compute="_compute_wesmea_threshold",
        store=True,
        readonly=False,
        precompute=True,
        # Kept on duplication by `copy` below, so that sales users can duplicate.
        copy=False,
        tracking=True,
        help="The order is only proposed for invoicing when the amount to invoice "
             "(excluding VAT, minus open down payments) is more than the minimum.",
    )
    wesmea_threshold_min = fields.Monetary(
        string="Minimum to Invoice",
        compute="_compute_wesmea_threshold",
        store=True,
        readonly=False,
        precompute=True,
        copy=False,
        tracking=True,
    )
    wesmea_threshold_warning = fields.Char(
        string="Invoicing Threshold Notice",
        compute="_compute_wesmea_threshold_warning",
        compute_sudo=True,
    )
    wesmea_open_advance_amount = fields.Monetary(
        string="Open Down Payment",
        compute="_compute_wesmea_open_advance_amount",
        compute_sudo=True,
        help="Posted down payments (excluding VAT) that are not deducted on an invoice yet.",
    )

    _wesmea_threshold_min_positive = models.Constraint(
        "CHECK(wesmea_threshold_min >= 0)",
        "The minimum to invoice must be 0 or more.",
    )

    # ------------------------------------------------------------------
    # Settings: from the template, changed by Sales Managers only
    # ------------------------------------------------------------------

    # Only the choice of template: editing a template changes no existing order.
    @api.depends("sale_order_template_id")
    def _compute_wesmea_threshold(self):
        for order in self:
            template = order.sale_order_template_id
            if template:
                order.wesmea_threshold_active = template.wesmea_threshold_active
                order.wesmea_threshold_min = template.wesmea_threshold_min
            else:
                order.wesmea_threshold_active = order.wesmea_threshold_active
                order.wesmea_threshold_min = order.wesmea_threshold_min

    def _wesmea_check_threshold_rights(self, expected):
        """`expected`: {field: value} a non-manager may end up with."""
        for name, value in expected.items():
            if self[name] != value:
                raise AccessError(self.env._(
                    "Only a Sales Manager can change the threshold invoicing settings."
                ))

    def _wesmea_may_change_threshold(self):
        return self.env.su or self.env.user.has_group("sales_team.group_sale_manager")

    @staticmethod
    def _wesmea_setting_of(record, name):
        """Value of `name` that `record` (order or template, maybe empty) stands for."""
        value = record[name] if record and name in record._fields else False
        return value or FIELD_DEFAULTS.get(name, value)

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        if not self._wesmea_may_change_threshold():
            from_context = any("default_%s" % name in self.env.context for name in THRESHOLD_FIELDS)
            for order, vals in zip(orders, vals_list):
                if from_context or any(name in vals for name in THRESHOLD_FIELDS):
                    template = order.sale_order_template_id
                    order._wesmea_check_threshold_rights(
                        {name: self._wesmea_setting_of(template, name) for name in THRESHOLD_FIELDS}
                    )
        return orders

    def write(self, vals):
        changed = [name for name in THRESHOLD_FIELDS if name in vals]
        if changed and not self._wesmea_may_change_threshold():
            # Saving the value of a newly chosen template, or the current value, is fine.
            template = self.env["sale.order.template"].browse(vals.get("sale_order_template_id"))
            for order in self:
                for name in changed:
                    source = template if template and name in TEMPLATE_FIELDS else order
                    if (vals[name] or FIELD_DEFAULTS.get(name, vals[name])) != self._wesmea_setting_of(source, name):
                        order._wesmea_check_threshold_rights({name: vals[name]})
        return super().write(vals)

    def copy(self, default=None):
        orders = super().copy(default)
        if not set(TEMPLATE_FIELDS) & set(default or {}):
            for source, order in zip(self, orders):
                # sudo: duplicating keeps the settings, also for sales users. A manual
                # block or release belongs to the original order and is not copied.
                order.sudo().write({name: source[name] for name in TEMPLATE_FIELDS})
        return orders

    # ------------------------------------------------------------------
    # Amounts
    # ------------------------------------------------------------------

    def _wesmea_threshold_exempt_lines(self):
        """Hook: lines that are invoiced whatever their amount."""
        self.ensure_one()
        return self.env["sale.order.line"]

    def _wesmea_threshold_lines(self):
        """The lines the minimum applies to and that have something to invoice."""
        self.ensure_one()
        lines = self.order_line.filtered(
            lambda line: not line.display_type
            and not line.is_downpayment
            and not float_is_zero(line.qty_to_invoice, precision_digits=6)
        )
        return lines - self._wesmea_threshold_exempt_lines()

    def _wesmea_threshold_advance_lines(self):
        """Hook: the open down payments that are subtracted before comparing."""
        self.ensure_one()
        return self._wesmea_open_advance_lines()

    def _wesmea_open_advance_lines(self):
        """Down payment lines that are posted and not deducted on any invoice.

        `qty_to_invoice` counts draft invoices too: a deduction on a draft
        invoice already takes the advance.
        """
        self.ensure_one()
        return self.order_line.filtered(
            lambda line: line.is_downpayment
            and not line.display_type
            and line.qty_to_invoice < 0
            and "posted" in line.invoice_lines.mapped("parent_state")
        )

    def _wesmea_untaxed_to_invoice(self, lines):
        """Amount excl. VAT of the quantities still to invoice of `lines`.

        Not core's `untaxed_amount_to_invoice`: that one ignores draft invoices,
        `qty_to_invoice` does not.
        """
        self.ensure_one()
        if not lines:
            return 0.0
        AccountTax = self.env["account.tax"]
        base_lines = [
            line._prepare_base_line_for_taxes_computation(quantity=line.qty_to_invoice)
            for line in lines
        ]
        AccountTax._add_tax_details_in_base_lines(base_lines, self.company_id)
        AccountTax._round_base_lines_tax_details(base_lines, self.company_id)
        return self.currency_id.round(sum(
            base_line["tax_details"]["total_excluded_currency"]
            + base_line["tax_details"]["delta_total_excluded_currency"]
            for base_line in base_lines
        ))

    def _wesmea_threshold_amounts(self):
        """(amount of the lines to invoice, open down payment), both excl. VAT."""
        self.ensure_one()
        amount = self._wesmea_untaxed_to_invoice(self._wesmea_threshold_lines())
        # Down payment lines have a negative quantity to invoice.
        advance = -self._wesmea_untaxed_to_invoice(self._wesmea_threshold_advance_lines())
        return amount, advance

    def _wesmea_is_above_threshold(self):
        """Whether an order that core finds "to invoice" stays so."""
        self.ensure_one()
        if any(line.invoice_status == "to invoice" for line in self._wesmea_threshold_exempt_lines()):
            return True
        amount, advance = self._wesmea_threshold_amounts()
        # Returns: the lines themselves are negative, always invoice (credit note).
        if self.currency_id.compare_amounts(amount, 0.0) < 0:
            return True
        return self.currency_id.compare_amounts(amount - advance, self.wesmea_threshold_min) > 0

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    @api.depends("wesmea_threshold_active", "wesmea_threshold_min", *AMOUNT_DEPENDS)
    def _compute_invoice_status(self):
        super()._compute_invoice_status()
        # Closed orders are "invoiced" for core and so not touched.
        for order in self:
            if (
                order.wesmea_threshold_active
                and order.invoice_status == "to invoice"
                and not order._wesmea_is_above_threshold()
            ):
                order.invoice_status = "no"

    @api.depends(
        "state", "invoicing_closed", "wesmea_threshold_active", "wesmea_threshold_min",
        *AMOUNT_DEPENDS,
    )
    @api.depends_context("lang")
    def _compute_wesmea_threshold_warning(self):
        for order in self:
            warning = False
            if order.wesmea_threshold_active and order.state == "sale" and not order.invoicing_closed:
                amount, advance = order._wesmea_threshold_amounts()
                currency = order.currency_id
                if (
                    currency.compare_amounts(amount, 0.0) > 0
                    and currency.compare_amounts(amount - advance, order.wesmea_threshold_min) <= 0
                ):
                    warning = self.env._(
                        "Amount to be invoiced but lower than limit: %(amount)s",
                        amount=currency.format(amount),
                    )
                    if not currency.is_zero(advance):
                        warning += " " + self.env._(
                            "(open advance: %(amount)s)", amount=currency.format(advance)
                        )
            order.wesmea_threshold_warning = warning

    @api.depends("state", *AMOUNT_DEPENDS)
    def _compute_wesmea_open_advance_amount(self):
        for order in self:
            # All open down payments, also those the threshold does not subtract.
            order.wesmea_open_advance_amount = -order._wesmea_untaxed_to_invoice(
                order._wesmea_open_advance_lines()
            )
