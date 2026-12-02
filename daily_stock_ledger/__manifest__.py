{
    'name': 'Daily Stock Report & Stock Ledger',
    'version': '19.0.1.0.0',
    'category': 'Inventory/Reporting',
    'summary': 'Historical Stock Report and Running Stock Ledger',
    'description': """
Daily Stock Report & Stock Ledger
==================================

Historical inventory reporting for any period, warehouse, location, product,
category, lot or serial number:

* Daily Stock Report (Whole Period / Day by Day) with Opening, Vendor Receipts,
  Customer Returns, Customer Deliveries, Vendor Returns, Adjustments, Scrap,
  Net Transfers, Manufacturing/Other and Closing Stock.
* Stock Ledger with Opening Balance and a chronological Running Balance across
  all transaction types.
* Configurable Fast/Slow/Non-Moving classification.
* PDF and Excel export, Analyze (pivot/graph) on stored report lines.

See README.md in the module folder for architecture, scope and limitations.
""",
    'author': 'Techbista',
    'website': 'https://www.techbista.com',
    'license': 'LGPL-3',
    'depends': ['stock', 'product', 'mail'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/movement_classification_data.xml',
        'report/daily_stock_report_action.xml',
        'report/daily_stock_report_templates.xml',
        'report/stock_ledger_report_action.xml',
        'report/stock_ledger_report_templates.xml',
        'views/daily_stock_report_views.xml',
        'views/daily_stock_report_line_views.xml',
        'views/stock_ledger_views.xml',
        'views/stock_movement_config_views.xml',
        'views/menu_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
