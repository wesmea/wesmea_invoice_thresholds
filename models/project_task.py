"""Mark tasks of orders that reached their maximum in the timesheet task picker."""
import logging

from odoo import api, models

_logger = logging.getLogger(__name__)

PREFIXES = {"lock": "\u26d4", "warning": "\u26a0\ufe0f"}


class ProjectTask(models.Model):
    _inherit = "project.task"

    # The context key is the one the timesheet task field of core sends.
    @api.depends_context("hr_timesheet_display_remaining_hours", "formatted_display_name")
    def _compute_display_name(self):
        super()._compute_display_name()
        if not self.env.context.get("hr_timesheet_display_remaining_hours"):
            return
        for task in self:
            order = task.sudo().sale_line_id.order_id
            prefix = order.wesmea_max_reached and PREFIXES.get(order.wesmea_max_action)
            if prefix:
                task.display_name = f"{prefix} {task.display_name}"
