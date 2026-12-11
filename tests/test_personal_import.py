import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook

from services.personal_repository import PersonalRepository
from services.personal_service import PersonalService
from tests.factories import familiar, raw

HEADERS = ["Registro CAL", "Apellidos", "Nombres", "Titular Apellidos", "Titular Nombres",
           "Parentesco", "Caducidad"]


def write_workbook(path: Path, rows: list[list]) -> Path:
    book = Workbook()
    for row in rows:
        book.active.append(row)
    book.save(path)
    book.close()
    return path


class PersonalImportTest(unittest.TestCase):
    def test_excel_persistence_padding_dates_and_duplicates(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            excel = write_workbook(root / "familiares.xlsx", [
                HEADERS,
                [1006777, " berenguel  jurado ", "Fernando Gabriel", "Contreras Egúsquiza",
                 "Carmen Esperanza", "cónyuge", datetime(2028, 10, 22)],
                ["777", "Lopez", "Luis", "Lopez", "Pedro", "Hijo", "05/09/2027"],
                [None] * 7,
            ])
            familiares = PersonalService.cargar(excel)
            self.assertEqual(familiares, [
                familiar(),
                familiar("000777", "LOPEZ", "LUIS", "LOPEZ", "PEDRO", "HIJO", "2027-09-05"),
            ])
            repository = PersonalRepository(root / "familiares.sqlite3")
            self.assertEqual(repository.guardar(familiares + [familiar("777", nombres="OTRO")]), (2, 1))
            self.assertEqual(repository.guardar(familiares), (0, 2))
            self.assertEqual(PersonalRepository(repository.path).listar(), familiares)
            with closing(sqlite3.connect(repository.path)) as connection:
                with self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(
                        "INSERT INTO Familiares (NCAL, Apellidos, Nombres, TitularApellidos, TitularNombres,"
                        " Parentesco, Caducidad) VALUES ('000777', 'A', 'B', 'C', 'D', 'E', '2028-01-01')")

    def test_header_aliases_and_extra_columns(self):
        with tempfile.TemporaryDirectory() as folder:
            excel = write_workbook(Path(folder) / "alias.xlsx", [
                ["Extra", "Nombres Titular", "Apellido", "Nombre", "N° CAL", "Apellidos Titular",
                 "Fecha de Caducidad", "Parentesco"],
                ["x", "Carmen Esperanza", "Berenguel Jurado", "Fernando Gabriel", 1006777.0,
                 "Contreras Egúsquiza", "2028-10-22", "Cónyuge"],
            ])
            self.assertEqual(PersonalService.cargar(excel), [familiar()])

    def test_invalid_rows_report_row_number(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            row = [1, "Perez", "Ana", "Perez", "Juan", "Hija", "01/01/2028"]

            def changed(index, value):
                values = list(row)
                values[index] = value
                return values

            for rows, message in (
                ([HEADERS, row, changed(0, None)], "Fila 3"),
                ([HEADERS, changed(0, "12A")], "Fila 2.*numeros"),
                ([HEADERS, changed(2, None)], "Fila 2.*nombres del familiar"),
                ([HEADERS, changed(3, None)], "Fila 2.*apellidos del titular"),
                ([HEADERS, changed(5, " ")], "Fila 2.*parentesco"),
                ([HEADERS, changed(6, "31/02/2028")], "Fila 2.*no es una fecha valida"),
                ([HEADERS, changed(6, "mañana")], "Fila 2.*DD/MM/AAAA"),
                ([HEADERS[:-1], row[:-1]], "Caducidad"),
                ([HEADERS], "no contiene"),
            ):
                with self.subTest(message=message):
                    excel = write_workbook(root / "invalid.xlsx", rows)
                    with self.assertRaisesRegex(ValueError, message):
                        PersonalService.cargar(excel)

    def test_invalid_import_rolls_back(self):
        with tempfile.TemporaryDirectory() as folder:
            repository = PersonalRepository(Path(folder) / "familiares.sqlite3")
            with self.assertRaises(sqlite3.IntegrityError):
                repository.guardar([familiar("1"), familiar("2", parentesco="")])
            self.assertEqual(repository.listar(), [])


class PersonalSaveTest(unittest.TestCase):
    def test_save_updates_fields_photo_and_ncal_without_duplicate(self):
        with tempfile.TemporaryDirectory() as folder:
            repository = PersonalRepository(Path(folder) / "familiares.sqlite3")
            repository.guardar_persona(PersonalService.normalizar(raw(ncal="1"), foto=b"photo-1"))
            self.assertEqual(repository.listar(), [familiar("000001")])
            self.assertEqual(repository.obtener_foto("000001"), b"photo-1")
            updated = PersonalService.normalizar(raw(ncal="2", parentesco="hijo", caducidad="1/2/2030"))
            repository.guardar_persona(updated, "000001")
            restored = PersonalRepository(repository.path)
            self.assertEqual(restored.listar(), [familiar("000002", parentesco="HIJO", caducidad="2030-02-01")])
            self.assertIsNone(restored.obtener_foto("000002"))
            self.assertIsNone(restored.obtener_foto("000001"))
            repository.guardar_persona(updated, "000002")
            self.assertEqual(len(repository.listar()), 1)

    def test_listar_loads_photos_only_when_asked(self):
        with tempfile.TemporaryDirectory() as folder:
            repository = PersonalRepository(Path(folder) / "familiares.sqlite3")
            repository.guardar_persona(familiar(foto=b"jpeg"))
            self.assertIsNone(repository.listar()[0].foto)
            self.assertEqual(repository.listar(con_fotos=True)[0].foto, b"jpeg")

    def test_duplicate_and_invalid_save_preserve_existing_people(self):
        with tempfile.TemporaryDirectory() as folder:
            repository = PersonalRepository(Path(folder) / "familiares.sqlite3")
            first, second = familiar("000001"), familiar("000002", nombres="LUIS")
            repository.guardar([first, second])
            with self.assertRaisesRegex(ValueError, "Ya existe"):
                repository.guardar_persona(second, "000001")
            with self.assertRaisesRegex(ValueError, "Ya existe"):
                repository.guardar_persona(familiar("000001", nombres="OTRA"))
            with self.assertRaisesRegex(ValueError, "obligatorio"):
                repository.guardar_persona(familiar(""))
            with self.assertRaisesRegex(ValueError, "numeros"):
                repository.guardar_persona(familiar("A1"))
            with self.assertRaisesRegex(ValueError, "ya no existe"):
                repository.guardar_persona(familiar("000003"), "999999")
            self.assertEqual(repository.listar(), [first, second])
