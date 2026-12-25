import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)


class SaleOrderTemplate(models.Model):
    _inherit = "sale.order.template"

    # Copied to the order when it is created from this template.
    wesmea_threshold_active = fields.Boolean(
        string="Threshold Invoicing",
        help="Orders from this template are only proposed for invoicing above the minimum.",
    )
    wesmea_threshold_min = fields.Float(string="Minimum to Invoice", digits="Product Price")

    _wesmea_threshold_min_positive = models.Constraint(
        "CHECK(wesmea_threshold_min >= 0)",
        "The minimum to invoice must be 0 or more.",
    )
