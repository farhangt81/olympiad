from io import BytesIO

from django.test import SimpleTestCase
from openpyxl import load_workbook

from .admin_excel import excel_response


class StaffReportTests(SimpleTestCase):
    def test_literal_text_and_rtl_headers(self):
        rows = [("=1+1", "الف\x01ب"), ("#REF!", "۰۰۱۲۳")]
        response = excel_response("report.xlsx", "جلسات", ("عنوان", "مبحث"), rows)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn('filename="report.xlsx"', response["Content-Disposition"])
        sheet = load_workbook(BytesIO(response.content)).active
        self.assertTrue(sheet.sheet_view.rightToLeft)
        self.assertEqual(sheet.freeze_panes, "A2")
        self.assertEqual(sheet.auto_filter.ref, "A1:B3")
        self.assertEqual(sheet["A2"].data_type, "s")
        self.assertEqual(sheet["A3"].data_type, "s")
        self.assertEqual(list(sheet.values)[1:], [("=1+1", "الفب"), ("#REF!", "۰۰۱۲۳")])
