# -*- coding: utf-8 -*-
{
    'name': 'WESMEA Invoice Thresholds',
    'version': '20.0.1.0.1',
    'category': 'Sales',
    'summary': 'Do not propose small amounts for invoicing: a minimum per sales order',
    'description': """
Threshold Invoicing per sales order: the order only becomes "To Invoice" when the amount to be
invoiced (excluding VAT, minus open down payments) is more than a minimum.

* Switch and minimum on the sales order, copied from the quotation template.
* Below the minimum the order shows the amount that is waiting.
* Only Sales Managers change the settings.
* Invoicing by hand stays possible.
""",
    'author': 'Wesmea',
    'website': 'https://www.wesmea.com',
    'license': 'OPL-1',
    'depends': ['sale_management'],
    'data': [
        'views/sale_order_views.xml',
        'views/sale_order_template_views.xml',
    ],
    'installable': True,
    'auto_install': False,
    'application': False,
}
