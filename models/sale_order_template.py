import logging

from odoo import fields, models

from .sale_order_max import MAX_ACTIONS

_logger = logging.getLogger(__name__)


class SaleOrderTemplate(models.Model):
    _inherit = "sale.order.template"

    # Copied to the order when it is created from this template.
    wesmea_threshold_active = fields.Boolean(
        string="Threshold Invoicing",
        help="Orders from this template are only proposed for invoicing above the minimum.",
    )
    wesmea_threshold_min = fields.Float(string="Minimum to Invoice", digits="Product Price")

    wesmea_threshold_max = fields.Float(string="Maximum Open Amount", digits="Product Price")
    wesmea_max_action = fields.Selection(
        MAX_ACTIONS, string="When the Maximum is Reached", default="activity")
    wesmea_max_invoice = fields.Boolean(
        string="Create Draft Invoice",
        help="When the maximum is reached, a draft invoice is made of all that is to invoice.",
    )

    _wesmea_threshold_min_positive = models.Constraint(
        "CHECK(wesmea_threshold_min >= 0)",
        "The minimum to invoice must be 0 or more.",
    )
    _wesmea_threshold_max_valid = models.Constraint(
        "CHECK(wesmea_threshold_max >= 0 AND "
        "(wesmea_threshold_max = 0 OR wesmea_threshold_max >= wesmea_threshold_min))",
        "The maximum must be empty, or above 0 and at least the minimum.",
    )
