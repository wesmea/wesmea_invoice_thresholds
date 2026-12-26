"""Invoicing maximum: react when too much is open on a sales order.

Exposure (excluding VAT) is what the customer has not paid or not been invoiced
for yet. When it reaches the maximum the order gets the chosen action: a To-Do,
a warning, or a lock on new time. The stored flag ``wesmea_max_reached`` is
updated when the settings of the order change, when the amounts of a line change,
when time is booked, when the payment status of an invoice changes, when a draft
invoice is deleted, and by a daily cron (safety net).

With "Create Draft Invoice" the order also gets one draft invoice, of all that is
to invoice, each time the maximum becomes reached. It is made by the cron, not
during the time booking, and waits while the order still has draft invoices.

Hook: ``_wesmea_max_applies`` (and ``_wesmea_max_triggers``) lets another module
exclude orders from the maximum.
"""
import logging

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

MAX_MODES = [
    ("auto", "Automatic"),
    ("blocked", "Blocked"),
    ("released", "Released"),
]
MAX_ACTIONS = [
    ("activity", "Activity"),
    ("warning", "Warning"),
    ("lock", "Lock Time Registration"),
]
# A change of one of these can change whether the maximum is reached.
MAX_TRIGGERS = {
    "state", "invoicing_closed", "wesmea_threshold_active", "wesmea_threshold_min",
    "wesmea_threshold_max", "wesmea_max_mode", "wesmea_max_action", "wesmea_max_invoice",
}
ACTIVITY_XMLID = "wesmea_invoice_thresholds.mail_activity_type_max"
CRON_XMLID = "wesmea_invoice_thresholds.ir_cron_update_max"


class SaleOrder(models.Model):
    _inherit = "sale.order"

    # Own compute: adding these fields must not recompute the minimum of existing orders.
    wesmea_threshold_max = fields.Monetary(
        string="Maximum Open Amount",
        compute="_compute_wesmea_threshold_max",
        store=True,
        readonly=False,
        precompute=True,
        copy=False,
        tracking=True,
        help="Excluding VAT: unpaid invoices and work not invoiced yet, minus open down "
             "payments. 0 means no maximum.",
    )
    wesmea_max_action = fields.Selection(
        MAX_ACTIONS,
        string="When the Maximum is Reached",
        compute="_compute_wesmea_max_action",
        store=True,
        readonly=False,
        precompute=True,
        copy=False,
        tracking=True,
    )
    wesmea_max_mode = fields.Selection(
        MAX_MODES,
        string="Maximum Control",
        default="auto",
        copy=False,
        tracking=True,
        help="Automatic: compares the open amount with the maximum. Blocked: the maximum "
             "counts as reached until you change this. Released: never reached until you "
             "change this.",
    )
    wesmea_max_reason = fields.Char(string="Reason", copy=False, tracking=True)
    wesmea_max_reached = fields.Boolean(
        string="Maximum Reached", readonly=True, copy=False, tracking=True)
    # Own compute, for the same reason as the maximum itself.
    wesmea_max_invoice = fields.Boolean(
        string="Create Draft Invoice",
        compute="_compute_wesmea_max_invoice",
        store=True,
        readonly=False,
        precompute=True,
        copy=False,
        tracking=True,
        help="When the maximum is reached, a draft invoice is made of all that is to invoice.",
    )
    # A draft invoice still has to be made; it can be waiting for other drafts.
    wesmea_max_invoice_pending = fields.Boolean(
        string="Invoice Still to Create", readonly=True, copy=False)
    # Why it waits is written in the chatter once, not at every cron run.
    wesmea_max_invoice_noted = fields.Boolean(
        string="Waiting Reason Logged", readonly=True, copy=False)
    wesmea_max_applies = fields.Boolean(
        string="Maximum Applies",
        compute="_compute_wesmea_max_applies",
        compute_sudo=True,
    )
    wesmea_max_exposure = fields.Monetary(
        string="Open Amount",
        compute="_compute_wesmea_max_exposure",
        compute_sudo=True,
    )
    wesmea_max_warning = fields.Char(
        string="Invoicing Maximum Notice",
        compute="_compute_wesmea_max_warning",
        compute_sudo=True,
    )

    _wesmea_threshold_max_valid = models.Constraint(
        "CHECK(wesmea_threshold_max >= 0 AND "
        "(wesmea_threshold_max = 0 OR wesmea_threshold_max >= wesmea_threshold_min))",
        "The maximum must be empty, or above 0 and at least the minimum.",
    )

    @api.constrains("wesmea_max_mode", "wesmea_max_reason")
    def _check_wesmea_max_reason(self):
        for order in self:
            if order.wesmea_max_mode in ("blocked", "released") and not order.wesmea_max_reason:
                raise ValidationError(self.env._("Give a reason for blocking or releasing the order."))

    @api.depends("sale_order_template_id")
    def _compute_wesmea_threshold_max(self):
        for order in self:
            template = order.sale_order_template_id
            order.wesmea_threshold_max = (
                template.wesmea_threshold_max if template else order.wesmea_threshold_max)

    # Not shared with the maximum: on create, Odoo leaves the other fields of a shared
    # compute empty when one of them is given, and without an action there is no To-Do.
    @api.depends("sale_order_template_id")
    def _compute_wesmea_max_action(self):
        for order in self:
            template = order.sale_order_template_id
            order.wesmea_max_action = (
                (template.wesmea_max_action if template else order.wesmea_max_action)
                or "activity")

    @api.depends("sale_order_template_id")
    def _compute_wesmea_max_invoice(self):
        for order in self:
            template = order.sale_order_template_id
            order.wesmea_max_invoice = (
                template.wesmea_max_invoice if template else order.wesmea_max_invoice)

    def _wesmea_max_applies(self):
        """Hook: whether this order can have a maximum at all."""
        self.ensure_one()
        return True

    @api.depends("order_line")
    def _compute_wesmea_max_applies(self):
        for order in self:
            order.wesmea_max_applies = order._wesmea_max_applies()

    def _wesmea_max_triggers(self):
        """Hook: the order fields whose change can change whether the maximum is reached."""
        return MAX_TRIGGERS

    # ------------------------------------------------------------------
    # Amounts
    # ------------------------------------------------------------------

    def _wesmea_compute_exposure(self):
        """Open amount of the order, excluding VAT, in the order currency.

        Unpaid part of posted invoices and credit notes, plus what is not on a
        posted invoice yet (lines still to invoice and drafts), minus open down
        payments. A closed order only keeps what is unpaid.
        """
        self.ensure_one()
        if self.state != "sale":
            return 0.0
        lines = self.order_line.filtered(lambda line: not line.display_type)
        total = 0.0
        for invoice_line in lines.invoice_lines:
            move = invoice_line.move_id
            if move.move_type not in ("out_invoice", "out_refund"):
                continue
            sign = -1 if move.move_type == "out_refund" else 1
            if move.state == "posted":
                # "In payment" = payment registered, bank statement not reconciled yet: paid.
                if move.payment_state not in ("paid", "in_payment") and not move.currency_id.is_zero(move.amount_total):
                    total += sign * invoice_line.price_subtotal * move.amount_residual / move.amount_total
            elif move.state == "draft" and not self.invoicing_closed:
                # A down payment on a draft only counts when it is being taken back
                # (negative): a draft advance is not work, nor is its draft credit note.
                if invoice_line.sale_line_ids.filtered("is_downpayment") and invoice_line.price_subtotal >= 0:
                    continue
                total += sign * invoice_line.price_subtotal
        if not self.invoicing_closed:
            total += self._wesmea_untaxed_to_invoice(
                lines.filtered(lambda line: not line.is_downpayment and line.qty_to_invoice))
            # Negative: down payment lines have a negative quantity to invoice.
            total += self._wesmea_untaxed_to_invoice(self._wesmea_open_advance_lines())
        return self.currency_id.round(total)

    def _wesmea_is_max_reached(self):
        self.ensure_one()
        if (self.state != "sale" or not self.wesmea_threshold_active
                or not self._wesmea_max_applies()):
            return False
        if self.wesmea_max_mode in ("blocked", "released"):
            return self.wesmea_max_mode == "blocked"
        maximum = self.wesmea_threshold_max
        return bool(maximum) and self.currency_id.compare_amounts(
            self.sudo()._wesmea_compute_exposure(), maximum) >= 0

    @api.depends(
        "state", "invoicing_closed", "order_line.invoice_lines.move_id.amount_residual",
        "order_line.invoice_lines.move_id.payment_state",
        "order_line.qty_to_invoice", "order_line.price_unit", "order_line.discount",
        "order_line.tax_ids", "order_line.invoice_lines.parent_state",
        "order_line.qty_delivered", "order_line.qty_invoiced",
    )
    def _compute_wesmea_max_exposure(self):
        for order in self:
            order.wesmea_max_exposure = order._wesmea_compute_exposure()

    @api.depends("wesmea_max_reached", "wesmea_max_mode", "wesmea_max_reason",
                 "wesmea_max_action", "wesmea_threshold_max", "wesmea_max_exposure",
                 "amount_total", "amount_untaxed")
    @api.depends_context("lang")
    def _compute_wesmea_max_warning(self):
        for order in self:
            warning = False
            if order.wesmea_max_reached:
                if order.wesmea_max_mode == "blocked":
                    warning = self.env._("Order blocked: %(reason)s", reason=order.wesmea_max_reason)
                else:
                    warning = self.env._(
                        "Invoicing maximum reached (%(maximum)s excl. VAT).",
                        maximum=order.currency_id.format(order.wesmea_threshold_max))
                    needed = order._wesmea_down_payment_needed()
                    if needed:
                        warning += " " + self.env._(
                            "More than %(amount)s incl. VAT has to be paid (open invoices or a "
                            "down payment) to get below the maximum.",
                            amount=order.currency_id.format(needed))
                if order.wesmea_max_action == "lock":
                    warning += " " + self.env._("No new time can be booked.")
            order.wesmea_max_warning = warning

    def _wesmea_down_payment_needed(self):
        """Down payment incl. VAT that has to be exceeded to get below the maximum.

        A down payment is split over the VAT rates like the whole order, so the
        same ratio converts the amount excluding VAT.
        """
        self.ensure_one()
        excess = self.wesmea_max_exposure - self.wesmea_threshold_max
        if not self.wesmea_threshold_max or self.currency_id.compare_amounts(excess, 0.0) < 0:
            return 0.0
        ratio = self.amount_total / self.amount_untaxed if self.amount_untaxed else 1.0
        return self.currency_id.round(excess * ratio)

    # ------------------------------------------------------------------
    # State and actions
    # ------------------------------------------------------------------

    def _wesmea_update_max_state(self, action_chosen=False, invoice_chosen=False):
        """Store whether the maximum is reached and keep the To-Do in step.

        A To-Do is made when the maximum becomes reached, or when "Activity" is
        chosen while it is: one the user marked done is not made again. In the
        same way a draft invoice is asked for when the maximum becomes reached,
        or when it is switched on (or the control set to automatic) while it is.
        """
        ask_invoice = False
        for order in self.sudo():
            reached = order._wesmea_is_max_reached()
            changed = reached != order.wesmea_max_reached
            if changed:
                order.wesmea_max_reached = reached
            activities = order.activity_search([ACTIVITY_XMLID])
            if not reached:
                if activities:
                    order.activity_feedback([ACTIVITY_XMLID])
            elif order.wesmea_max_action != "activity":
                # Only on a change of action: the draft invoice keeps a To-Do of its
                # own when there is nothing left to invoice.
                if action_chosen:
                    activities.unlink()
            elif (changed or action_chosen) and not activities:
                order._wesmea_schedule_max_activity()

            # A manual block asks for no invoice.
            wanted = reached and order.wesmea_max_invoice and order.wesmea_max_mode == "auto"
            if not wanted:
                if order.wesmea_max_invoice_pending or order.wesmea_max_invoice_noted:
                    order.write({"wesmea_max_invoice_pending": False,
                                 "wesmea_max_invoice_noted": False})
            elif changed or invoice_chosen:
                order.write({"wesmea_max_invoice_pending": True,
                             "wesmea_max_invoice_noted": False})
                ask_invoice = True
        if ask_invoice:
            # Right after this transaction, apart from the time booking.
            self.env.ref(CRON_XMLID).sudo()._trigger()

    # ------------------------------------------------------------------
    # Draft invoice
    # ------------------------------------------------------------------

    def _wesmea_create_max_invoices(self):
        """Make the asked draft invoices, order by order: a failure stops no other."""
        for order in self.sudo():
            order = order.with_company(order.company_id).with_context(
                lang=order.user_id.lang or order.env.lang)
            try:
                with self.env.cr.savepoint():
                    order._wesmea_create_max_invoice()
            except UserError as error:
                # For example a missing account: tell, and try again next time.
                reason = str(error)
                _logger.warning("No invoice for the maximum of %s: %s", order.name, reason)
                order._wesmea_note_waiting(order.env._(
                    "The invoice for the reached maximum could not be created: %(error)s",
                    error=reason))
            except Exception:
                _logger.exception("Could not create the invoice for the maximum of %s.", order.name)

    def _wesmea_note_waiting(self, message):
        """Write once in the chatter why the invoice is not there yet."""
        self.ensure_one()
        if not self.wesmea_max_invoice_noted:
            self.message_post(body=message, subtype_xmlid="mail.mt_note")
            self.wesmea_max_invoice_noted = True

    def _wesmea_create_max_invoice(self):
        """One draft invoice of all that is to invoice, or the reason why not."""
        self.ensure_one()
        lines = self._get_invoiceable_lines(final=True).filtered(
            lambda line: not line.display_type)
        amount = self._wesmea_untaxed_to_invoice(lines)
        drafts = self.order_line.invoice_lines.move_id.filtered(
            lambda move: move.state == "draft" and move.move_type in ("out_invoice", "out_refund"))
        # Drafts first: they can hold everything, which is not "nothing left".
        if drafts:
            if self.currency_id.compare_amounts(amount, 0.0) > 0:
                self._wesmea_note_waiting(self.env._(
                    "The invoice of %(amount)s excl. VAT for the reached maximum could not be "
                    "created: there are still draft invoices. It is created once they are "
                    "confirmed or deleted.", amount=self.currency_id.format(amount)))
            return
        note = False
        if not lines.filtered(lambda line: not line.is_downpayment):
            note = self.env._("Nothing is left to invoice: follow up the payment of the open invoices.")
            if not self.activity_search([ACTIVITY_XMLID]):
                self._wesmea_schedule_max_activity(note)
        elif self.currency_id.compare_amounts(amount, 0.0) <= 0:
            # An invoice would become a credit note.
            note = self.env._(
                "No invoice was created for the reached maximum: the open down payments are "
                "larger than what is to invoice.")
        else:
            # Read before invoicing: the amounts that made the maximum reached.
            exposure = self._wesmea_compute_exposure()
            invoices = self._create_invoices(final=True)
            # The invoice itself says why it was made without anybody asking.
            for invoice in invoices:
                invoice.message_post(body=self.env._(
                    "Created automatically: the open amount of sales order %(order)s is "
                    "%(exposure)s excl. VAT, which reaches the invoicing maximum of "
                    "%(maximum)s excl. VAT.",
                    order=self._get_html_link(),
                    exposure=self.currency_id.format(exposure),
                    maximum=self.currency_id.format(self.wesmea_threshold_max),
                ), subtype_xmlid="mail.mt_note")
            note = self.env._(
                "Draft invoice %(invoice)s created because the invoicing maximum is reached.",
                invoice=Markup(", ").join(move._get_html_link() for move in invoices))
        self.message_post(body=note, subtype_xmlid="mail.mt_note")
        self.write({"wesmea_max_invoice_pending": False, "wesmea_max_invoice_noted": False})

    def _wesmea_schedule_max_update(self):
        """Update the stored flag of these orders once, just before the commit.

        Time booking and payments change many records at once, and the amounts
        are only complete when everything is computed.
        """
        orders = self.sudo().filtered(
            lambda order: order.wesmea_max_reached or (
                order.wesmea_threshold_active
                and (order.wesmea_threshold_max or order.wesmea_max_mode == "blocked")))
        if not orders:
            return
        precommit = self.env.cr.precommit
        pending = precommit.data.get("wesmea_max_orders")
        if pending is None:
            pending = precommit.data["wesmea_max_orders"] = set()
            env = self.env

            @precommit.add
            def update_maximum():
                ids = precommit.data.pop("wesmea_max_orders", set())
                env["sale.order"].sudo().browse(sorted(ids)).exists()._wesmea_update_max_state_safely()

        pending.update(orders.ids)

    def _wesmea_update_max_state_safely(self):
        """Update order by order: a failure must not stop the others, or the payment."""
        for order in self:
            try:
                # No flush by the savepoint: this also runs inside a precommit hook.
                with self.env.cr.savepoint(flush=False):
                    order._wesmea_update_max_state()
                    self.env.flush_all()
            except Exception:
                self.env.invalidate_all(flush=False)
                _logger.exception("Could not update the invoicing maximum of %s.", order.name)

    def _wesmea_schedule_max_activity(self, note=False):
        self.ensure_one()
        user = self.user_id or self.team_id.user_id
        if not user:
            _logger.warning(
                "Invoicing maximum reached on %s: no salesperson or team leader for a To-Do.", self.name)
            return
        env = self.with_context(lang=user.lang).env
        self.activity_schedule(
            ACTIVITY_XMLID,
            user_id=user.id,
            note=note or env._("The invoicing maximum of this order is reached."),
        )

    @api.model
    def _wesmea_cron_update_max(self):
        orders = self.search([
            "|", ("wesmea_max_reached", "=", True),
            "&", ("wesmea_threshold_active", "=", True),
            "|", ("wesmea_threshold_max", ">", 0), ("wesmea_max_mode", "=", "blocked"),
        ])
        orders._wesmea_update_max_state_safely()
        self.search([("wesmea_max_invoice_pending", "=", True)])._wesmea_create_max_invoices()

    def write(self, vals):
        result = super().write(vals)
        if "wesmea_threshold_active" in vals and not vals["wesmea_threshold_active"]:
            # Switching the threshold off lifts a manual block or release.
            self.filtered(lambda order: order.wesmea_max_mode != "auto").sudo().write(
                {"wesmea_max_mode": "auto", "wesmea_max_reason": False})
        if self._wesmea_max_triggers() & set(vals):
            self.filtered(
                lambda order: order.wesmea_max_reached
                or order.wesmea_threshold_max or order.wesmea_max_mode == "blocked"
            )._wesmea_update_max_state(
                action_chosen="wesmea_max_action" in vals,
                invoice_chosen=bool({"wesmea_max_invoice", "wesmea_max_mode"} & set(vals)),
            )
        return result
