from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from services.personal_service import PersonalData, PersonalService


class PersonalExportService:
    HEADERS = [official for official, _ in PersonalService.HEADERS.values()] + ["Impreso"]
    WIDTHS = [14, 28, 28, 28, 28, 16, 14, 10]

    @classmethod
    def exportar(cls, familiares: list[PersonalData], output_path: str | Path) -> None:
        """Exporta con los mismos encabezados que acepta la importacion (sin fotos)."""
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Familiares"
        sheet.append(cls.HEADERS)
        try:
            for row, familiar in enumerate(familiares, start=2):
                values = (familiar.ncal, familiar.apellidos, familiar.nombres,
                          familiar.titular_apellidos, familiar.titular_nombres, familiar.parentesco)
                for column, value in enumerate(values, start=1):
                    cell = sheet.cell(row, column, value)
                    # Se conserva el texto literal: ceros iniciales y valores que empiezan por '='.
                    cell.data_type = "s"
                    cell.number_format = "@"
                    cell.alignment = Alignment(vertical="center")
                cell = sheet.cell(row, len(values) + 1, date.fromisoformat(familiar.caducidad))
                cell.number_format = "DD/MM/YYYY"
                cell.alignment = Alignment(vertical="center")
                cell = sheet.cell(row, len(values) + 2, familiar.impreso_texto)
                cell.alignment = Alignment(horizontal="center", vertical="center")
            for cell in sheet[1]:
                cell.fill = PatternFill("solid", fgColor="217346")
                cell.font = Font(color="FFFFFF", bold=True)
                cell.alignment = Alignment(vertical="center")
            sheet.row_dimensions[1].height = 25
            for cell, width in zip(sheet[1], cls.WIDTHS):
                sheet.column_dimensions[cell.column_letter].width = width
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            workbook.save(output_path)
        finally:
            workbook.close()
