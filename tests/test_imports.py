import base64
import io
import unittest
from openpyxl import Workbook
from seller_backend.imports import xlsx_costs_to_csv


def workbook(rows,extra_sheet=False):
    w=Workbook();s=w.active;s.title='Costs'
    for row in rows:s.append(row)
    if extra_sheet:w.create_sheet('Other').append(['data'])
    b=io.BytesIO();w.save(b)
    return base64.b64encode(b.getvalue()).decode()


class ImportTests(unittest.TestCase):
    def test_xlsx_preserves_cost_rows(self):
        data=workbook([['marketplace','sku','currency','product','shipping','duty'],['US','sku1','USD',4,1,1]])
        text=xlsx_costs_to_csv(data)
        self.assertIn('US,sku1,USD,4,1,1',text)

    def test_formula_is_not_executed_or_imported(self):
        data=workbook([['marketplace','sku','currency','product','shipping','duty'],['US','sku1','USD','=4+4',1,1]])
        with self.assertRaises(ValueError):xlsx_costs_to_csv(data)

    def test_multiple_sheets_require_selection(self):
        data=workbook([['marketplace','sku','currency','product','shipping','duty']],True)
        with self.assertRaises(ValueError):xlsx_costs_to_csv(data)
        self.assertIn('marketplace',xlsx_costs_to_csv(data,'Costs'))

    def test_invalid_file_and_unbounded_input_rejected(self):
        for value in ('not base64!',base64.b64encode(b'not a zip').decode()):
            with self.assertRaises(ValueError):xlsx_costs_to_csv(value)
