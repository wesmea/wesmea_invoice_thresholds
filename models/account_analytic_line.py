"""Invoicing maximum: lock on new time, and refresh of the order when time changes."""
import logging

from odoo import api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# Writing one of these can move a timesheet to another order line.
LINE_FIELDS = {"project_id", "task_id", "so_line", "employee_id"}
# Writing one of these changes the open amount of an order.
AMOUNT_FIELDS = LINE_FIELDS | {"unit_amount"}


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    def _wesmea_locked_orders(self):
        """{timesheet: its order} for the timesheets on a locked order."""
        locked = {}
        for line in self.sudo():
            order = line.so_line.order_id
            if (line.project_id and order.wesmea_max_reached
                    and order.wesmea_max_action == "lock"):
                locked[line.id] = order
        return locked

    def _wesmea_lock_exempt(self):
        """System processes and imports are never stopped."""
        return self.env.su or self.env.context.get("import_file")

    def _wesmea_raise_locked(self, order):
        raise UserError(self.env._(
            "No new time can be booked on %(order)s: its invoicing maximum is reached or the "
            "order is blocked. Contact a Sales Manager.",
            order=order.name,
        ))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if not self._wesmea_lock_exempt():
            locked = lines._wesmea_locked_orders()
            if locked:
                # The error rolls the creation back.
                self._wesmea_raise_locked(next(iter(locked.values())))
        lines.sudo().so_line.order_id._wesmea_schedule_max_update()
        return lines

    def write(self, vals):
        check = bool(LINE_FIELDS & set(vals)) and not self._wesmea_lock_exempt()
        refresh = bool(AMOUNT_FIELDS & set(vals))
        old_orders = self.sudo().so_line.order_id if refresh else self.env["sale.order"]
        # Old entries stay editable: only moving an entry onto a locked order is refused.
        before = {line.id: line.so_line.order_id.id for line in self.sudo()} if check else {}
        result = super().write(vals)
        if check:
            for line_id, order in self._wesmea_locked_orders().items():
                if before.get(line_id) != order.id:
                    self._wesmea_raise_locked(order)
        if refresh:
            (old_orders | self.sudo().so_line.order_id)._wesmea_schedule_max_update()
        return result

    def unlink(self):
        orders = self.sudo().so_line.order_id
        result = super().unlink()
        orders._wesmea_schedule_max_update()
        return result
