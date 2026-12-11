import tempfile
import unittest
from pathlib import Path

from services.personal_repository import PersonalRepository
from tests.factories import familiar


class PersonalSearchTest(unittest.TestCase):
    def test_family_and_titular_names_accents_ncal_order_and_all_results(self):
        with tempfile.TemporaryDirectory() as folder:
            repository = PersonalRepository(Path(folder) / "familiares.sqlite3")
            people = [("ZETA", "ROSA"), ("RAMOS", "ANA"), ("LOPEZ", "LUIS"), ("ÁLVAREZ", "DIEGO")]
            people += [("PEREZ", f"ROBERTO {i:02}") for i in range(15)]
            repository.guardar([familiar(str(1000 + i), apellidos, nombres, "TITULAR", "PRINCIPAL")
                                for i, (apellidos, nombres) in enumerate(people)])
            repository.guardar([familiar("9999", "SOLO", "UNO", "CONTRERAS EGÚSQUIZA", "CARMEN")])
            matches = repository.listar("r")
            self.assertEqual(len(matches), 20)
            self.assertEqual([d.apellidos for d in matches[:2]], ["ÁLVAREZ", "LOPEZ"])
            self.assertEqual(repository.listar("ana ram")[0].nombres, "ANA")
            self.assertEqual(repository.listar("ramos ana")[0].nombres, "ANA")
            self.assertEqual(repository.listar("alvarez")[0].apellidos, "ÁLVAREZ")
            self.assertEqual([d.nombre_completo for d in repository.listar("egusquiza")], ["SOLO UNO"])
            self.assertEqual([d.nombre_completo for d in repository.listar("carmen contreras")], ["SOLO UNO"])
            self.assertEqual([d.nombre_completo for d in repository.listar("001002")], ["LOPEZ LUIS"])
            self.assertEqual(repository.listar("%"), [])
            self.assertEqual(repository.listar("nadie"), [])
            self.assertEqual(len(repository.listar("")), 20)
