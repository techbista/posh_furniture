{
    'name': 'Product Cost History',
    'version': '19.0.1.0.0',
    'summary': 'Log every change of the product cost, per variant and company, with its source.',
    'description': """
Product Cost History
=====================

Records every change of a product variant's cost, per company, at the moment it happens:

* Opening cost, on install, for every variant in every company.
* Receipts, customer returns and lot-valuation deliveries.
* Manual updates and imports.
* Automatic revaluations made by Odoo's own stock valuation engine.

Each history line keeps the old cost, the new cost, its source, its reference document, the
quantity involved and the user responsible, so the cost of any product on any past date - and
why it changed - can always be found. A "Cost History" tab is added to the product form.
""",
    'category': 'Inventory',
    'author': 'Tech Bista',
    'depends': ['stock_account'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/product_cost_history_views.xml',
    ],
    'license': 'LGPL-3',
    'images': ['static/description/logo.png'],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'auto_install': False,
}
