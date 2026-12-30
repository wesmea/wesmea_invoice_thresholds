# -*- coding: utf-8 -*-
{
    'name': 'WESMEA Invoice Thresholds',
    'version': '20.0.2.2.5',
    'category': 'Sales',
    'summary': 'A minimum and a maximum amount to invoice per sales order',
    'description': """
Threshold Invoicing per sales order: a minimum and a maximum, excluding VAT.

* Minimum: the order only becomes "To Invoice" when the amount to invoice (minus open down
  payments) is more than it. Below it the order shows the amount that is waiting.
* Maximum (optional): when the unpaid and not yet invoiced amount reaches it, a To-Do, a warning
  or a lock on new time. A Sales Manager can also block or release an order by hand. It is checked
  as soon as order lines, booked time or invoices change, and shows the down payment needed.
  Optionally a draft invoice of all that is to invoice, each time the maximum is reached.
* Settings on the sales order, copied from the quotation template; only Sales Managers change them.
* Invoicing by hand stays possible.
""",
    'author': 'Wesmea',
    'website': 'https://www.wesmea.com',
    'license': 'OPL-1',
    'depends': ['sale_management', 'sale_timesheet'],
    'data': [
        'data/mail_activity_type_data.xml',
        'data/ir_cron_data.xml',
        'views/sale_order_views.xml',
        'views/sale_order_template_views.xml',
    ],
    'installable': True,
    'auto_install': False,
    'application': False,
}
