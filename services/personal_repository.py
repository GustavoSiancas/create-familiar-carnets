import os
import sqlite3
import sys
import unicodedata
from contextlib import closing
from pathlib import Path

from services.personal_service import PersonalData, PersonalService

COLUMNS = "NCAL, Apellidos, Nombres, TitularApellidos, TitularNombres, Parentesco, Caducidad, Impreso"


def default_database_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "CarnetFamiliares" / "familiares.sqlite3"
    return Path(__file__).resolve().parent.parent / "data" / "familiares.sqlite3"


def _values(familiar: PersonalData) -> tuple:
    return (PersonalService.normalizar_ncal(familiar.ncal), familiar.apellidos, familiar.nombres, familiar.titular_apellidos,
            familiar.titular_nombres, familiar.parentesco, familiar.caducidad, int(familiar.impreso))


class PersonalRepository:
    def __init__(self, database_path: Path | None = None) -> None:
        self.path = Path(database_path) if database_path is not None else default_database_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS Familiares (
                    Id INTEGER PRIMARY KEY,
                    NCAL TEXT NOT NULL UNIQUE CHECK (length(trim(NCAL)) > 0),
                    Apellidos TEXT NOT NULL CHECK (length(trim(Apellidos)) > 0),
                    Nombres TEXT NOT NULL CHECK (length(trim(Nombres)) > 0),
                    TitularApellidos TEXT NOT NULL CHECK (length(trim(TitularApellidos)) > 0),
                    TitularNombres TEXT NOT NULL CHECK (length(trim(TitularNombres)) > 0),
                    Parentesco TEXT NOT NULL CHECK (length(trim(Parentesco)) > 0),
                    Caducidad TEXT NOT NULL CHECK (length(trim(Caducidad)) > 0),
                    Impreso INTEGER NOT NULL DEFAULT 0 CHECK (Impreso IN (0, 1)),
                    Foto BLOB
                )
            """)
            # Bases creadas antes de existir la columna Impreso: se agrega con NO por defecto.
            existing = {row[1] for row in connection.execute("PRAGMA table_info(Familiares)")}
            if "Impreso" not in existing:
                connection.execute("ALTER TABLE Familiares ADD COLUMN Impreso INTEGER NOT NULL "
                                   "DEFAULT 0 CHECK (Impreso IN (0, 1))")

    def guardar(self, familiares: list[PersonalData]) -> tuple[int, int]:
        """Importa en una transaccion; conserva los Registro CAL existentes sin modificarlos."""
        inserted = 0
        with closing(sqlite3.connect(self.path)) as connection, connection:
            for familiar in familiares:
                cursor = connection.execute(f"""
                    INSERT INTO Familiares ({COLUMNS}, Foto) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (NCAL) DO NOTHING
                """, (*_values(familiar), familiar.foto))
                inserted += cursor.rowcount
        return inserted, len(familiares) - inserted

    def guardar_persona(self, familiar: PersonalData, original_ncal: str | None = None) -> None:
        """Crea un familiar o actualiza el seleccionado (datos y foto), incluso si cambia su Registro CAL."""
        PersonalService.validar(familiar)
        try:
            with closing(sqlite3.connect(self.path)) as connection, connection:
                if original_ncal is None:
                    connection.execute(
                        f"INSERT INTO Familiares ({COLUMNS}, Foto) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (*_values(familiar), familiar.foto),
                    )
                else:
                    cursor = connection.execute("""
                        UPDATE Familiares SET NCAL=?, Apellidos=?, Nombres=?, TitularApellidos=?,
                            TitularNombres=?, Parentesco=?, Caducidad=?, Impreso=?, Foto=?
                        WHERE NCAL=?
                    """, (*_values(familiar), familiar.foto, original_ncal))
                    if cursor.rowcount != 1:
                        raise ValueError("El familiar seleccionado ya no existe en la base de datos.")
        except sqlite3.IntegrityError as exc:
            ncal = PersonalService.normalizar_ncal(familiar.ncal)
            raise ValueError(f"Ya existe otro familiar con el Registro CAL {ncal}.") from exc

    def eliminar(self, ncal: str) -> None:
        with closing(sqlite3.connect(self.path)) as connection, connection:
            cursor = connection.execute("DELETE FROM Familiares WHERE NCAL=?", (ncal,))
            if cursor.rowcount != 1:
                raise ValueError("El familiar seleccionado ya no existe en la base de datos.")

    def marcar_impreso(self, ncal: str, impreso: bool = True) -> bool:
        """Cambia solo Impreso; devuelve False si ese Registro CAL no esta guardado."""
        with closing(sqlite3.connect(self.path)) as connection, connection:
            cursor = connection.execute("UPDATE Familiares SET Impreso=? WHERE NCAL=?",
                                        (int(impreso), PersonalService.normalizar_ncal(ncal)))
        return cursor.rowcount == 1

    def obtener_foto(self, ncal: str) -> bytes | None:
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute("SELECT Foto FROM Familiares WHERE NCAL=?", (ncal,)).fetchone()
        return None if row is None else row[0]

    def listar(self, search: str = "", con_fotos: bool = False) -> list[PersonalData]:
        """Busca por fragmento del nombre del familiar o del titular (sin tildes ni mayusculas)
        o del Registro CAL. Sin con_fotos, foto queda en None para no cargar las imagenes."""
        def normalize(value: str) -> str:
            return "".join(char for char in unicodedata.normalize("NFD", value.casefold())
                           if unicodedata.category(char) != "Mn")

        foto = "Foto" if con_fotos else "NULL"
        with closing(sqlite3.connect(self.path)) as connection:
            connection.create_function("NORMALIZE", 1, normalize)
            rows = connection.execute(f"""
                SELECT {COLUMNS}, {foto}
                FROM Familiares
                WHERE instr(NORMALIZE(Apellidos || ' ' || Nombres), NORMALIZE(?1)) > 0
                   OR instr(NORMALIZE(Nombres || ' ' || Apellidos), NORMALIZE(?1)) > 0
                   OR instr(NORMALIZE(TitularApellidos || ' ' || TitularNombres), NORMALIZE(?1)) > 0
                   OR instr(NORMALIZE(TitularNombres || ' ' || TitularApellidos), NORMALIZE(?1)) > 0
                   OR instr(NCAL, trim(?1)) > 0
                ORDER BY NORMALIZE(Apellidos || ' ' || Nombres), NCAL
            """, (search.strip(),)).fetchall()
        return [PersonalData(*row[:7], impreso=bool(row[7]), foto=row[8]) for row in rows]

