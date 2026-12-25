"""Shared workbook format for staff reports from Django admin."""
from datetime import date, time

from django.http import HttpResponse
from django.utils.http import content_disposition_header
from django.utils.cache import add_never_cache_headers
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def excel_response(filename, sheet_title, headers, rows):
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(sheet_title)
    sheet.sheet_view.rightToLeft = True
    sheet.freeze_panes = "A2"
    for index, title in enumerate(headers, 1):
        width = 42 if any(word in title for word in ("عنوان", "موضوع", "مبحث", "لینک", "نشانی")) else 23
        sheet.column_dimensions[get_column_letter(index)].width = width

    header_fill = PatternFill("solid", fgColor="14504E")
    header_font = Font(name="Tahoma", bold=True, color="FFFFFF", size=11)
    stripe = PatternFill("solid", fgColor="EDF6F5")
    alignment = Alignment(horizontal="right", vertical="center", wrap_text=True)

    def format_row(values, number):
        for value in values:
            if isinstance(value, str):
                # Write user input literally, including leading '=' and Excel error strings.
                cell = WriteOnlyCell(sheet, value=ILLEGAL_CHARACTERS_RE.sub("", value))
                cell.data_type = "s"
            else:
                cell = WriteOnlyCell(sheet, value=value)
                if isinstance(value, time):
                    cell.number_format = "hh:mm"
                elif isinstance(value, date):
                    cell.number_format = "yyyy-mm-dd"
            cell.alignment = alignment
            if number == 1:
                cell.font = header_font
                cell.fill = header_fill
            elif number % 2:
                cell.fill = stripe
            yield cell

    sheet.row_dimensions[1].height = 30
    sheet.append(format_row(headers, 1))
    count = 1
    for count, values in enumerate(rows, start=2):
        sheet.append(format_row(values, count))
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{count}"
    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = content_disposition_header(True, filename)
    add_never_cache_headers(response)
    workbook.save(response)
    return response
