from io import BytesIO

from django.http import HttpResponse
from django.template.loader import get_template

from xhtml2pdf import pisa
from openpyxl import Workbook
from openpyxl.styles import Font


def render_to_pdf(template_src, context_dict=None, filename='report.pdf'):
    context_dict = context_dict or {}
    template = get_template(template_src)
    html = template.render(context_dict)

    result = BytesIO()
    pdf = pisa.pisaDocument(BytesIO(html.encode("utf-8")), result)

    if pdf.err:
        return None

    response = HttpResponse(result.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def export_to_excel(headers, rows, filename='report.xlsx', sheet_name='Report'):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = sheet_name

    for col_num, header in enumerate(headers, 1):
        cell = worksheet.cell(row=1, column=col_num)
        cell.value = header
        cell.font = Font(bold=True)

    for row_num, row_data in enumerate(rows, 2):
        for col_num, value in enumerate(row_data, 1):
            worksheet.cell(row=row_num, column=col_num, value=value)

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    workbook.save(response)
    return response