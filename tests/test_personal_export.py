import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from services.personal_export_service import PersonalExportService
from services.personal_service import PersonalService
from tests.factories import familiar


class PersonalExportTest(unittest.TestCase):
    def test_export_can_be_imported_with_leading_zeroes_and_dates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "familiares.xlsx"
            familiares = [familiar("000123"), familiar("004567", nombres="=LUIS", caducidad="2027-01-31", impreso=True)]
            PersonalExportService.exportar(familiares, path)
            self.assertEqual(PersonalService.cargar(path), familiares)
            book = load_workbook(path)
            sheet = book.active
            self.assertEqual([cell.value for cell in sheet[1]],
                             ["Registro CAL", "Apellidos", "Nombres", "Titular Apellidos",
                              "Titular Nombres", "Parentesco", "Caducidad", "Impreso"])
            self.assertEqual(sheet["A2"].value, "000123")
            self.assertEqual(sheet["A2"].data_type, "s")
            self.assertEqual(sheet["C3"].data_type, "s")
            self.assertEqual(sheet["G2"].value, datetime(2028, 10, 22))
            self.assertEqual(sheet["G2"].number_format, "DD/MM/YYYY")
            self.assertEqual((sheet["H2"].value, sheet["H3"].value), ("NO", "SI"))
            book.close()
