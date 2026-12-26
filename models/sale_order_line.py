"""Refresh the invoicing maximum of the order when the amounts of a line change.

Hooked on the computes, not on ``write``: a delivered quantity coming from stock
or timesheets is computed and never passes through ``write``.
"""
import logging

from odoo import models

_logger = logging.getLogger(__name__)


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _compute_amount(self):
        # Price, discount, taxes and ordered quantity.
        super()._compute_amount()
        self._wesmea_schedule_order_max_update()

    def _compute_qty_to_invoice(self):
        # Delivered and invoiced quantity, also of a new line.
        super()._compute_qty_to_invoice()
        self._wesmea_schedule_order_max_update()

    def _wesmea_schedule_order_max_update(self):
        # Only notes the orders: writing on them inside a compute is not allowed.
        # Lines still being edited in a form have no real id and are skipped.
        self.filtered("id").sudo().order_id._wesmea_schedule_max_update()
