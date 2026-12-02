# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

import base64
import io

import xlsxwriter

from odoo import models


class StockExcelExportMixin(models.AbstractModel):
    """Shared XLSX writing helpers (section 12). Both the Daily Stock
    Report and the Stock Ledger wizard use these so headers, number
    formatting and totals stay consistent (section 12 requirements:
    numeric cells stay numeric, frozen headers, filters, column widths,
    totals/subtotals, generation timestamp)."""
    _name = 'stock.excel.export.mixin'
    _description = 'XLSX Export Helpers'

    def _xlsx_new_workbook(self):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        formats = {
            'header': workbook.add_format({'bold': True, 'bg_color': '#DDE6F0', 'border': 1}),
            'bold': workbook.add_format({'bold': True}),
            'number': workbook.add_format({'num_format': '#,##0.00'}),
            'number_bold': workbook.add_format({'bold': True, 'num_format': '#,##0.00', 'top': 1}),
            'date': workbook.add_format({'num_format': 'yyyy-mm-dd'}),
        }
        return output, workbook, formats

    def _xlsx_write_table(self, sheet, formats, headers, rows, numeric_cols=None, start_row=0):
        numeric_cols = numeric_cols or set()
        for col, title in enumerate(headers):
            sheet.write(start_row, col, title, formats['header'])
            sheet.set_column(col, col, max(12, len(title) + 2))
        for r, row in enumerate(rows, start=start_row + 1):
            for col, value in enumerate(row):
                if col in numeric_cols:
                    sheet.write_number(r, col, value or 0.0, formats['number'])
                else:
                    sheet.write(r, col, value if value is not None else '')
        sheet.freeze_panes(start_row + 1, 0)
        if rows:
            sheet.autofilter(start_row, 0, start_row + len(rows), len(headers) - 1)
        return start_row + len(rows) + 1

    def _xlsx_finalize(self, output, workbook, filename):
        workbook.close()
        data = output.getvalue()
        output.close()
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': base64.b64encode(data),
            'res_model': self._name,
            'res_id': self.id if isinstance(self.id, int) else False,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }
