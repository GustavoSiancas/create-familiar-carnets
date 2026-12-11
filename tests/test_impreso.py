import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from PIL import Image, ImageChops

from models.constants import FRONT_TEMPLATE_PATH, RENDER_SCALE
from services.carnet_service import CarnetService
from services.personal_repository import PersonalRepository
from services.personal_service import PersonalService
from tests.factories import familiar, raw
from tests.test_personal_import import HEADERS, write_workbook


class ImpresoTest(unittest.TestCase):
    def test_default_no_mark_and_update(self):
        with tempfile.TemporaryDirectory() as folder:
            repository = PersonalRepository(Path(folder) / "familiares.sqlite3")
            repository.guardar_persona(familiar("000001"))
            self.assertFalse(repository.listar()[0].impreso)
            self.assertTrue(repository.marcar_impreso("1"))
            self.assertTrue(repository.listar()[0].impreso)
            self.assertFalse(repository.marcar_impreso("999"))
            repository.guardar_persona(familiar("000001", impreso=False), "000001")
            self.assertFalse(repository.listar()[0].impreso)

    def test_old_database_gets_impreso_column_with_no(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "familiares.sqlite3"
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.execute("""CREATE TABLE Familiares (Id INTEGER PRIMARY KEY, NCAL TEXT NOT NULL UNIQUE,
                    Apellidos TEXT NOT NULL, Nombres TEXT NOT NULL, TitularApellidos TEXT NOT NULL,
                    TitularNombres TEXT NOT NULL, Parentesco TEXT NOT NULL, Caducidad TEXT NOT NULL, Foto BLOB)""")
                connection.execute("INSERT INTO Familiares (NCAL, Apellidos, Nombres, TitularApellidos, "
                                   "TitularNombres, Parentesco, Caducidad) VALUES "
                                   "('000001', 'A', 'B', 'C', 'D', 'E', '2028-01-01')")
            repository = PersonalRepository(path)
            self.assertFalse(repository.listar()[0].impreso)
            repository.marcar_impreso("000001")
            self.assertTrue(PersonalRepository(path).listar()[0].impreso)

    def test_excel_impreso_column_is_optional(self):
        with tempfile.TemporaryDirectory() as folder:
            row = [1, "Perez", "Ana", "Perez", "Juan", "Hija", "01/01/2028"]
            excel = write_workbook(Path(folder) / "a.xlsx", [HEADERS + ["Impreso"], row + ["Sí"],
                                                             row[:1] + ["X"] + row[2:] + [None],
                                                             [None] * 7 + ["NO"]])
            self.assertEqual([d.impreso for d in PersonalService.cargar(excel)], [True, False])
            excel = write_workbook(Path(folder) / "b.xlsx", [HEADERS + ["Impreso"], row + ["quizas"]])
            with self.assertRaisesRegex(ValueError, "Fila 2.*SI o NO"):
                PersonalService.cargar(excel)


class PreviewWithoutDataTest(unittest.TestCase):
    def test_preview_accepts_empty_or_partial_data(self):
        service = CarnetService()
        empty = PersonalService.normalizar({}, validar=False)
        carnet = service.generar_carnet(empty, validar=False)
        with Image.open(FRONT_TEMPLATE_PATH) as template:
            expected = template.convert("RGB").resize(
                (template.width * RENDER_SCALE, template.height * RENDER_SCALE), Image.Resampling.LANCZOS)
        self.assertIsNone(ImageChops.difference(carnet.convert("RGB"), expected).getbbox())

        partial = PersonalService.normalizar(raw(ncal="12A", caducidad="mañana", parentesco=""), validar=False)
        self.assertEqual((partial.ncal, partial.caducidad, partial.parentesco), ("12A", "", ""))
        drawn = service.generar_carnet(partial, validar=False).convert("RGB")
        self.assertIsNotNone(ImageChops.difference(drawn, expected).getbbox())
        with self.assertRaises(ValueError):
            service.generar_carnet(partial)
