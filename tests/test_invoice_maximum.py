from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from odoo.addons.sale.tests.common import TestSaleCommon

ACTIVITY = "wesmea_invoice_thresholds.mail_activity_type_max"


@tagged("post_install", "-at_install")
class TestInvoiceMaximum(TestSaleCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Texts are compared: the database default may be Dutch.
        cls.env = cls.env(context={**cls.env.context, "lang": "en_US"})
        cls.product = cls.env["product.product"].create({
            "name": "Maximum Service",
            "type": "service",
            "invoice_policy": "delivery",
            "list_price": 100.0,
            "taxes_id": False,
            "property_account_income_id": cls.company_data["default_account_revenue"].id,
        })
        cls.salesman = new_test_user(
            cls.env, login="wesmea_max_salesman",
            groups="sales_team.group_sale_salesman,hr_timesheet.group_hr_timesheet_user")
        cls.manager = new_test_user(
            cls.env, login="wesmea_max_manager", groups="sales_team.group_sale_manager")
        cls.employee = cls.env["hr.employee"].sudo().create({
            "name": "Maximum Employee", "user_id": cls.salesman.id})

    def _create_order(self, maximum=1000.0, **values):
        order = self.env["sale.order"].create({
            "partner_id": self.partner_a.id,
            "user_id": self.salesman.id,
            "wesmea_threshold_active": True,
            "wesmea_threshold_max": maximum,
            "order_line": [Command.create({
                "product_id": self.product.id,
                "product_uom_qty": 100,
                "price_unit": 100.0,
                "tax_ids": False,
            })],
            **values,
        })
        order.action_confirm()
        return order

    def _deliver(self, order, quantity):
        order.order_line.filtered(
            lambda line: not line.is_downpayment and not line.display_type
        ).qty_delivered = quantity

    def _advance(self, order, amount):
        wizard = self.env["sale.advance.payment.inv"].with_context(
            active_model="sale.order", active_ids=order.ids, active_id=order.id,
        ).create({
            "sale_order_ids": [Command.set(order.ids)],
            "advance_payment_method": "fixed",
            "fixed_amount": amount,
        })
        advance = wizard._create_invoices(order)
        advance.action_post()
        return advance

    def _pay(self, move):
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=move.ids,
        ).create({})._create_payments()

    def _cron(self):
        self.env["sale.order"]._wesmea_cron_update_max()

    def _activities(self, order):
        return order.activity_search([ACTIVITY])

    def _activity_details(self, order):
        """Diagnostic text: every To-Do of the order, also manual or done ones."""
        activities = self.env["mail.activity"].sudo().with_context(active_test=False).search([
            ("res_model", "=", "sale.order"), ("res_id", "=", order.id)])
        return "action=%s reached=%s salesperson=%s activities=%s" % (
            order.wesmea_max_action, order.wesmea_max_reached, order.user_id.login,
            activities.read(["activity_type_id", "user_id", "automated", "active"]))

    def _timesheet_task(self, order):
        # sudo: the test user may not create projects; time is still booked as the salesman.
        project = self.env["project.project"].sudo().create({
            "name": "Maximum Project", "allow_timesheets": True, "allow_billable": True,
            "partner_id": order.partner_id.id,
        })
        return self.env["project.task"].sudo().create({
            "name": "Maximum Task", "project_id": project.id,
            "sale_line_id": order.order_line[:1].id,
            # wesmea_fish_project, when installed, only allows time on assigned tasks.
            "user_ids": [Command.set(self.salesman.ids)],
        })

    def _log(self, task, **values):
        return self.env["account.analytic.line"].with_user(self.salesman).create({
            "name": "work", "project_id": task.project_id.id, "task_id": task.id,
            "employee_id": self.employee.id, "unit_amount": 1.0, **values,
        })

    # ------------------------------------------------------------------
    # Exposure
    # ------------------------------------------------------------------

    def test_exposure_follows_work_draft_invoice_and_payment(self):
        order = self._create_order()
        self._deliver(order, 4)
        self.assertEqual(order.wesmea_max_exposure, 400)
        invoice = order._create_invoices()
        self.assertEqual(order.wesmea_max_exposure, 400, "a draft is not invoiced yet")
        invoice.action_post()
        self.assertEqual(order.wesmea_max_exposure, 400, "posted but unpaid")
        self._pay(invoice)
        order.invalidate_recordset()
        self.assertEqual(order.wesmea_max_exposure, 0)

    def test_exposure_subtracts_an_open_advance(self):
        order = self._create_order()
        advance = self._advance(order, 1000)
        order.invalidate_recordset()
        self.assertEqual(order.wesmea_max_exposure, 0, "unpaid advance: invoice minus advance")
        self._pay(advance)
        self._deliver(order, 15)
        order.invalidate_recordset()
        self.assertEqual(order.wesmea_max_exposure, 500, "1500 of work, 1000 paid in advance")

    def test_closed_order_keeps_only_unpaid(self):
        order = self._create_order()
        self._deliver(order, 4)
        order._create_invoices().action_post()
        self._deliver(order, 9)
        self.assertEqual(order.wesmea_max_exposure, 900)
        order.action_close_invoicing()
        order.invalidate_recordset()
        self.assertEqual(order.wesmea_max_exposure, 400)

    # ------------------------------------------------------------------
    # Reached, modes, actions
    # ------------------------------------------------------------------

    def test_cron_reaches_and_clears(self):
        order = self._create_order()
        self.assertEqual(order.wesmea_max_action, "activity", "default when only the amount is given")
        self._deliver(order, 9)
        self._cron()
        self.assertFalse(order.wesmea_max_reached)
        self._deliver(order, 10)
        self._cron()
        self.assertTrue(order.wesmea_max_reached, "equal to the maximum is reached")
        self.assertEqual(len(self._activities(order)), 1, self._activity_details(order))
        self._cron()
        self.assertEqual(len(self._activities(order)), 1, "no duplicate To-Do")
        self._deliver(order, 5)
        self._cron()
        self.assertFalse(order.wesmea_max_reached)
        self.assertFalse(self._activities(order), "closed when cleared")

    def test_no_maximum_never_reached(self):
        order = self._create_order(maximum=0)
        self._deliver(order, 90)
        self._cron()
        self.assertFalse(order.wesmea_max_reached)
        self.assertFalse(order.wesmea_max_warning)

    def test_blocked_and_released(self):
        order = self._create_order(maximum=0)
        order.write({"wesmea_max_mode": "blocked", "wesmea_max_reason": "late payer"})
        self.assertTrue(order.wesmea_max_reached, "blocked works without a maximum")
        self.assertIn("late payer", order.wesmea_max_warning)
        order.wesmea_threshold_max = 500
        self._deliver(order, 9)
        order.write({"wesmea_max_mode": "released", "wesmea_max_reason": "agreed"})
        self._cron()
        self.assertFalse(order.wesmea_max_reached)

    def test_switching_threshold_off_lifts_the_block(self):
        order = self._create_order()
        order.write({"wesmea_max_mode": "blocked", "wesmea_max_reason": "late payer"})
        order.wesmea_threshold_active = False
        self.assertFalse(order.wesmea_max_reached)
        self.assertEqual(order.wesmea_max_mode, "auto")

    def test_manual_mode_needs_a_reason(self):
        order = self._create_order()
        with self.assertRaises(ValidationError):
            order.wesmea_max_mode = "blocked"

    @mute_logger("odoo.sql_db")
    def test_maximum_below_minimum_is_refused(self):
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self._create_order(maximum=100, wesmea_threshold_min=200)

    def test_warning_action_makes_no_activity(self):
        order = self._create_order(wesmea_max_action="warning")
        self._deliver(order, 20)
        self._cron()
        self.assertTrue(order.wesmea_max_warning)
        self.assertFalse(self._activities(order))
        order.wesmea_max_action = "activity"
        self.assertTrue(self._activities(order), "chosen while reached")

    # ------------------------------------------------------------------
    # Lock and task picker
    # ------------------------------------------------------------------

    def test_lock_refuses_new_time_but_not_old_entries(self):
        order = self._create_order(wesmea_max_action="lock")
        task = self._timesheet_task(order)
        old = self._log(task)
        self.assertEqual(old.so_line.order_id, order)
        order.write({"wesmea_max_mode": "blocked", "wesmea_max_reason": "late payer"})
        with self.assertRaises(UserError):
            self._log(task)
        old.with_user(self.salesman).write({"name": "corrected", "unit_amount": 2.0})
        self.assertEqual(old.unit_amount, 2.0)
        # Imports and system code are exempt.
        self.env["account.analytic.line"].with_user(self.salesman).with_context(import_file=True).create({
            "name": "import", "project_id": task.project_id.id, "task_id": task.id,
            "employee_id": self.employee.id, "unit_amount": 1.0})

    def test_lock_refuses_moving_an_entry_onto_the_order(self):
        locked = self._create_order(wesmea_max_action="lock")
        free = self._create_order()
        locked_task = self._timesheet_task(locked)
        entry = self._log(self._timesheet_task(free))
        locked.write({"wesmea_max_mode": "blocked", "wesmea_max_reason": "late payer"})
        with self.assertRaises(UserError):
            entry.with_user(self.salesman).write(
                {"project_id": locked_task.project_id.id, "task_id": locked_task.id})

    def test_task_picker_prefix(self):
        order = self._create_order(wesmea_max_action="lock")
        task = self._timesheet_task(order)
        picker = task.with_context(hr_timesheet_display_remaining_hours=True)
        self.assertNotIn("\u26d4", picker.display_name)
        order.write({"wesmea_max_mode": "blocked", "wesmea_max_reason": "late payer"})
        task.invalidate_recordset(["display_name"])
        self.assertTrue(picker.display_name.startswith("\u26d4"))
        order.wesmea_max_action = "warning"
        task.invalidate_recordset(["display_name"])
        self.assertTrue(picker.display_name.startswith("\u26a0"))
        task.invalidate_recordset(["display_name"])
        self.assertNotIn("\u26a0", task.display_name, "only in the timesheet picker")

    # ------------------------------------------------------------------
    # Refresh without the cron, down payment needed
    # ------------------------------------------------------------------

    def test_booked_time_and_payment_refresh_the_flag(self):
        self.product.service_type = "timesheet"
        order = self._create_order(maximum=200, wesmea_max_action="lock")
        task = self._timesheet_task(order)
        self._log(task, unit_amount=3.0)
        self.env.cr.flush()
        self.assertTrue(order.wesmea_max_reached, "300 booked, maximum 200")
        with self.assertRaises(UserError):
            self._log(task)
        advance = self._advance(order, 150)
        self.env.cr.flush()
        self.assertTrue(order.wesmea_max_reached, "an unpaid advance changes nothing")
        self._pay(advance)
        self.env.cr.flush()
        self.assertFalse(order.wesmea_max_reached, "300 of work, 150 paid")
        self._log(task)

    def test_order_line_changes_refresh_the_flag(self):
        order = self._create_order()
        line = order.order_line
        self._deliver(order, 10)
        self.env.cr.flush()
        self.assertTrue(order.wesmea_max_reached, "delivered by hand")
        line.price_unit = 50.0
        self.env.cr.flush()
        self.assertFalse(order.wesmea_max_reached, "lower price")
        line.price_unit = 100.0
        self.env.cr.flush()
        self.assertTrue(order.wesmea_max_reached)
        line.discount = 50.0
        self.env.cr.flush()
        self.assertFalse(order.wesmea_max_reached, "discount")

    def test_deleting_a_draft_invoice_refreshes_the_flag(self):
        order = self._create_order()
        self._deliver(order, 12)
        invoice = order._create_invoices()
        invoice.write({"invoice_line_ids": [
            Command.update(invoice.invoice_line_ids.id, {"price_unit": 10.0})]})
        self.env.cr.flush()
        self.assertFalse(order.wesmea_max_reached, "the draft was lowered to 120")
        invoice.unlink()
        self.env.cr.flush()
        self.assertTrue(order.wesmea_max_reached, "1200 to invoice again")

    def test_warning_names_the_down_payment_needed(self):
        order = self._create_order()
        self._deliver(order, 15)
        self._cron()
        self.assertIn(order.currency_id.format(500), order.wesmea_max_warning)

    # ------------------------------------------------------------------
    # Draft invoice
    # ------------------------------------------------------------------

    def _invoices(self, order):
        order.invalidate_recordset()
        return order.order_line.invoice_lines.move_id

    def test_draft_invoice_once_when_reached(self):
        order = self._create_order(wesmea_max_invoice=True)
        self._deliver(order, 12)
        self._cron()
        invoice = self._invoices(order)
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(invoice.amount_untaxed, 1200)
        self.assertFalse(order.wesmea_max_invoice_pending)
        self.assertTrue(
            any("Created automatically" in body for body in invoice.message_ids.mapped("body")),
            "the invoice tells why it was made")
        # Confirmed but unpaid: still reached, and no second invoice for new work.
        invoice.action_post()
        self._deliver(order, 14)
        self._cron()
        self.assertEqual(self._invoices(order), invoice)

    def test_draft_invoice_waits_for_open_drafts(self):
        order = self._create_order()
        self._deliver(order, 4)
        first = order._create_invoices()
        self._deliver(order, 12)
        order.wesmea_max_invoice = True
        self._cron()
        self.assertEqual(self._invoices(order), first)
        self.assertTrue(order.wesmea_max_invoice_pending)
        messages = len(order.message_ids)
        self._cron()
        self.assertEqual(len(order.message_ids), messages, "the reason is logged once")
        first.action_post()
        self._cron()
        second = self._invoices(order) - first
        self.assertEqual(second.amount_untaxed, 800)

    def test_no_draft_invoice_without_the_switch_or_on_a_block(self):
        order = self._create_order()
        self._deliver(order, 12)
        self._cron()
        self.assertFalse(self._invoices(order))
        blocked = self._create_order(wesmea_max_invoice=True)
        self._deliver(blocked, 4)
        blocked.write({"wesmea_max_mode": "blocked", "wesmea_max_reason": "late payer"})
        self._cron()
        self.assertFalse(self._invoices(blocked))

    def test_nothing_left_to_invoice_gives_a_todo(self):
        order = self._create_order(wesmea_max_action="warning")
        self._deliver(order, 12)
        order._create_invoices().action_post()
        order.wesmea_max_invoice = True
        self._cron()
        self.assertEqual(len(self._invoices(order)), 1)
        self.assertEqual(len(self._activities(order)), 1)
        self.assertFalse(order.wesmea_max_invoice_pending)

    # ------------------------------------------------------------------
    # Rights, template, duplicate
    # ------------------------------------------------------------------

    def test_only_sales_manager_changes_maximum(self):
        order = self._create_order(maximum=0)
        as_salesman = order.with_user(self.salesman)
        for values in (
            {"wesmea_threshold_max": 500},
            {"wesmea_max_action": "lock"},
            {"wesmea_max_mode": "released", "wesmea_max_reason": "x"},
            {"wesmea_max_reached": True},
        ):
            with self.assertRaises(AccessError):
                as_salesman.write(values)
        # Saving the current values is not a change.
        as_salesman.write({"wesmea_max_action": "activity", "wesmea_max_mode": "auto"})
        order.with_user(self.manager).write({"wesmea_threshold_max": 500})

    def test_template_and_duplicate(self):
        template = self.env["sale.order.template"].create({
            "name": "Maximum Template", "wesmea_threshold_active": True,
            "wesmea_threshold_max": 800, "wesmea_max_action": "lock",
            "wesmea_max_invoice": True,
        })
        order = self.env["sale.order"].with_user(self.salesman).create({
            "partner_id": self.partner_a.id, "sale_order_template_id": template.id})
        self.assertEqual(order.wesmea_threshold_max, 800)
        self.assertEqual(order.wesmea_max_action, "lock")
        order.with_user(self.manager).write(
            {"wesmea_max_mode": "blocked", "wesmea_max_reason": "late payer"})
        duplicate = order.with_user(self.salesman).copy()
        self.assertEqual(duplicate.wesmea_threshold_max, 800)
        self.assertEqual(duplicate.wesmea_max_action, "lock")
        self.assertEqual(duplicate.wesmea_max_mode, "auto")
        self.assertTrue(order.wesmea_max_invoice and duplicate.wesmea_max_invoice)
