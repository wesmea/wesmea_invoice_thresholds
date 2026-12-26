"""Refresh the invoicing maximum of the orders when an invoice is paid, changed or deleted."""
import logging

from odoo import models

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = "account.move"

    def _compute_payment_state(self):
        super()._compute_payment_state()
        # Only notes the orders: writing on them inside a compute is not allowed.
        moves = self.filtered(lambda move: move.id and move.move_type in ("out_invoice", "out_refund"))
        moves.sudo().line_ids.sale_line_ids.order_id._wesmea_schedule_max_update()

    def unlink(self):
        # Read before deleting: a deleted draft puts its amounts back on the order.
        orders = self.sudo().line_ids.sale_line_ids.order_id
        result = super().unlink()
        orders._wesmea_schedule_max_update()
        return result
