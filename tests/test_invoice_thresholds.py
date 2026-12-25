from psycopg2 import IntegrityError

from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from odoo.addons.sale.tests.common import TestSaleCommon


@tagged("post_install", "-at_install")
class TestInvoiceThresholds(TestSaleCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Texts are compared: the database default may be Dutch.
        cls.env = cls.env(context={**cls.env.context, "lang": "en_US"})
        cls.product = cls.env["product.product"].create({
            "name": "Threshold Service",
            "type": "service",
            "invoice_policy": "delivery",
            "list_price": 100.0,
            "taxes_id": False,
            "property_account_income_id": cls.company_data["default_account_revenue"].id,
        })
        cls.salesman = new_test_user(
            cls.env, login="wesmea_threshold_salesman", groups="sales_team.group_sale_salesman")
        cls.manager = new_test_user(
            cls.env, login="wesmea_threshold_manager", groups="sales_team.group_sale_manager")
        cls.template = cls.env["sale.order.template"].create({
            "name": "Threshold Template",
            "wesmea_threshold_active": True,
            "wesmea_threshold_min": 250.0,
        })

    def _order_values(self, quantity=20, **values):
        return {
            "partner_id": self.partner_a.id,
            "order_line": [Command.create({
                "product_id": self.product.id,
                "product_uom_qty": quantity,
                "price_unit": 100.0,
                "tax_ids": False,
            })],
            **values,
        }

    def _create_order(self, minimum=500.0, **values):
        if minimum is not None:
            values.update(wesmea_threshold_active=True, wesmea_threshold_min=minimum)
        order = self.env["sale.order"].create(self._order_values(**values))
        order.action_confirm()
        return order

    def _deliver(self, order, quantity):
        order.order_line.filtered(lambda line: not line.is_downpayment and not line.display_type
                                  ).qty_delivered = quantity

    def _post_advance(self, order, amount, post=True):
        wizard = self.env["sale.advance.payment.inv"].with_context(
            active_model="sale.order", active_ids=order.ids, active_id=order.id,
        ).create({
            "sale_order_ids": [Command.set(order.ids)],
            "advance_payment_method": "fixed",
            "fixed_amount": amount,
        })
        advance = wizard._create_invoices(order)
        if post:
            advance.action_post()
        return advance

    # ------------------------------------------------------------------
    # Invoice status
    # ------------------------------------------------------------------

    def test_below_equal_above_minimum(self):
        order = self._create_order()
        self._deliver(order, 4)
        self.assertEqual(order.invoice_status, "no")
        self._deliver(order, 5)
        self.assertEqual(order.invoice_status, "no", "equal to the minimum is not more than it")
        self._deliver(order, 6)
        self.assertEqual(order.invoice_status, "to invoice")

    def test_threshold_off_is_core(self):
        order = self._create_order(minimum=None)
        self._deliver(order, 1)
        self.assertEqual(order.invoice_status, "to invoice")

    def test_switching_recomputes(self):
        order = self._create_order()
        self._deliver(order, 4)
        order.wesmea_threshold_min = 100
        self.assertEqual(order.invoice_status, "to invoice")
        order.wesmea_threshold_min = 500
        self.assertEqual(order.invoice_status, "no")
        order.wesmea_threshold_active = False
        self.assertEqual(order.invoice_status, "to invoice")

    def test_amount_excludes_vat(self):
        order = self._create_order()
        order.order_line.tax_ids = self.percent_tax(21)
        self._deliver(order, 5)  # 500 excl., 605 incl.
        self.assertEqual(order.invoice_status, "no")

    def test_draft_invoice_does_not_count_again(self):
        order = self._create_order()
        self._deliver(order, 6)
        order._create_invoices()
        self._deliver(order, 8)
        self.assertEqual(order.invoice_status, "no", "only the 200 that is not on the draft counts")

    def test_open_advance_is_subtracted(self):
        order = self._create_order()
        self._post_advance(order, 1000)
        self.assertEqual(order.wesmea_open_advance_amount, 1000)
        self._deliver(order, 8)  # the advance covers the work
        self.assertEqual(order.invoice_status, "no")
        self._deliver(order, 15)  # 1500 - 1000 = 500, not more than 500
        self.assertEqual(order.invoice_status, "no")
        self._deliver(order, 16)
        self.assertEqual(order.invoice_status, "to invoice")

    def test_draft_advance_is_not_subtracted(self):
        order = self._create_order()
        self._post_advance(order, 1000, post=False)
        self._deliver(order, 6)
        self.assertEqual(order.wesmea_open_advance_amount, 0)
        self.assertEqual(order.invoice_status, "to invoice")

    def test_returns_are_to_invoice(self):
        order = self._create_order()
        self._deliver(order, 8)
        order._create_invoices().action_post()
        self._deliver(order, 7)
        self.assertEqual(order.invoice_status, "to invoice")

    def test_below_minimum_is_not_in_orders_to_invoice(self):
        order = self._create_order()
        self._deliver(order, 4)
        domain = [("id", "=", order.id), ("invoice_status", "=", "to invoice")]
        self.assertFalse(self.env["sale.order"].search(domain))
        self.assertTrue(order._create_invoices(), "invoicing by hand stays possible")

    # ------------------------------------------------------------------
    # Indicator
    # ------------------------------------------------------------------

    def test_indicator(self):
        order = self._create_order()
        self.assertFalse(order.wesmea_threshold_warning, "nothing to invoice")
        self._deliver(order, 4)
        self.assertIn("lower than limit", order.wesmea_threshold_warning)
        self.assertNotIn("open advance", order.wesmea_threshold_warning)
        self._deliver(order, 6)
        self.assertFalse(order.wesmea_threshold_warning)
        self._post_advance(order, 1000)
        self.assertIn("open advance", order.wesmea_threshold_warning)
        order.wesmea_threshold_active = False
        self.assertFalse(order.wesmea_threshold_warning)

    def test_closed_order_has_no_indicator(self):
        order = self._create_order()
        self._deliver(order, 4)
        order.action_close_invoicing()
        self.assertEqual(order.invoice_status, "invoiced")
        self.assertFalse(order.wesmea_threshold_warning)
        order.action_reopen_order()
        self.assertEqual(order.invoice_status, "no")
        self.assertTrue(order.wesmea_threshold_warning)

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    @mute_logger("odoo.sql_db")
    def test_negative_minimum_is_refused(self):
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self._create_order(minimum=-1)

    def test_template_is_copied_once(self):
        order = self.env["sale.order"].with_user(self.salesman).create(
            self._order_values(sale_order_template_id=self.template.id))
        self.assertTrue(order.wesmea_threshold_active)
        self.assertEqual(order.wesmea_threshold_min, 250)
        self.template.wesmea_threshold_min = 999
        self.assertEqual(order.wesmea_threshold_min, 250, "a later template change is ignored")

    def test_duplicate_keeps_settings(self):
        order = self.env["sale.order"].with_user(self.salesman).create(
            self._order_values(sale_order_template_id=self.template.id))
        order.with_user(self.manager).wesmea_threshold_min = 700
        duplicate = order.with_user(self.salesman).copy()
        self.assertTrue(duplicate.wesmea_threshold_active)
        self.assertEqual(duplicate.wesmea_threshold_min, 700)

    def test_only_sales_manager_changes_settings(self):
        Order = self.env["sale.order"].with_user(self.salesman)
        order = Order.create(self._order_values())
        with self.assertRaises(AccessError):
            order.write({"wesmea_threshold_active": True})
        with self.assertRaises(AccessError):
            Order.create(self._order_values(wesmea_threshold_active=True))
        with self.assertRaises(AccessError):
            Order.with_context(default_wesmea_threshold_min=900).create(self._order_values())
        # Saving the current value is not a change.
        order.write({"wesmea_threshold_active": False})
        order.with_user(self.manager).write({"wesmea_threshold_active": True})
        self.assertTrue(order.wesmea_threshold_active)
