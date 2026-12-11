from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
import re
import unicodedata

from openpyxl import load_workbook

from models.constants import NCAL_DIGITS

MESES = ("ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SET", "OCT", "NOV", "DIC")


@dataclass(frozen=True)
class PersonalData:
    """Familiar del abogado titular. caducidad en formato ISO (AAAA-MM-DD)."""

    ncal: str
    apellidos: str
    nombres: str
    titular_apellidos: str
    titular_nombres: str
    parentesco: str
    caducidad: str
    impreso: bool = False
    foto: bytes | None = field(default=None, repr=False, compare=False)

    @property
    def impreso_texto(self) -> str:
        return "SI" if self.impreso else "NO"

    @property
    def nombre_completo(self) -> str:
        return f"{self.apellidos} {self.nombres}".strip()

    @property
    def titular_completo(self) -> str:
        return f"{self.titular_apellidos} {self.titular_nombres}".strip()


class PersonalService:
    # Encabezado oficial y alias aceptados (se comparan sin tildes, espacios ni simbolos).
    HEADERS = {
        "ncal": ("Registro CAL", ["Registro CAL", "Registro", "NCAL", "N CAL", "N° CAL",
                                  "Nº CAL", "Nro CAL", "Numero CAL", "CAL"]),
        "apellidos": ("Apellidos", ["Apellidos", "Apellido", "Apellidos Familiar"]),
        "nombres": ("Nombres", ["Nombres", "Nombre", "Nombres Familiar"]),
        "titular_apellidos": ("Titular Apellidos", ["Titular Apellidos", "Apellidos Titular"]),
        "titular_nombres": ("Titular Nombres", ["Titular Nombres", "Nombres Titular"]),
        "parentesco": ("Parentesco", ["Parentesco"]),
        "caducidad": ("Caducidad", ["Caducidad", "Fecha Caducidad", "Fecha de Caducidad",
                                    "Vencimiento", "Fecha Vencimiento"]),
    }
    # Columnas que pueden faltar en el Excel (se usa el valor por defecto).
    OPTIONAL_HEADERS = {
        "impreso": ("Impreso", ["Impreso", "Impresion"]),
    }

    @classmethod
    def cargar(cls, workbook_path: str | Path) -> list[PersonalData]:
        path = Path(workbook_path)
        if not path.exists():
            raise FileNotFoundError(f"No se encontro el archivo: {path}")

        try:
            workbook = load_workbook(path, data_only=True, read_only=True)
        except Exception as exc:
            raise ValueError(
                f"Archivo '{path.name}', estructura del Excel: no se pudo abrir. Detalle: {exc}"
            ) from exc
        try:
            rows = workbook.active.iter_rows(values_only=True)
            header_row = next(rows, ())
            columns = cls._resolve_columns(header_row)
            columns.update(cls._resolve_columns(header_row, cls.OPTIONAL_HEADERS, required=False))
            familiares: list[PersonalData] = []
            for row_number, values in enumerate(rows, start=2):
                raw = {key: cls._value(values, index) for key, index in columns.items()}
                if all(value is None or not str(value).strip()
                       for key, value in raw.items() if key != "impreso"):
                    continue
                familiares.append(cls.normalizar(raw, prefix=f"Fila {row_number}: "))

            if not familiares:
                raise ValueError("El archivo no contiene familiares para cargar.")
            return familiares
        finally:
            workbook.close()

    @classmethod
    def normalizar(cls, raw: dict, foto: bytes | None = None, prefix: str = "",
                   validar: bool = True) -> PersonalData:
        """Limpia y valida los datos de un familiar (de la UI o de una fila del Excel).

        Con validar=False (vista previa) no exige nada: los campos vacios quedan vacios
        y una caducidad que no se puede leer se omite."""
        caducidad = raw.get("caducidad")
        if not validar:
            try:
                caducidad = cls.normalizar_caducidad(caducidad)
            except ValueError:
                caducidad = ""
        data = PersonalData(
            ncal=cls.normalizar_ncal(raw.get("ncal")),
            apellidos=cls.normalizar_nombre(raw.get("apellidos")),
            nombres=cls.normalizar_nombre(raw.get("nombres")),
            titular_apellidos=cls.normalizar_nombre(raw.get("titular_apellidos")),
            titular_nombres=cls.normalizar_nombre(raw.get("titular_nombres")),
            parentesco=cls.normalizar_nombre(raw.get("parentesco")),
            caducidad=cls.normalizar_caducidad(caducidad, prefix),
            impreso=cls.normalizar_impreso(raw.get("impreso"), prefix),
            foto=foto,
        )
        if validar:
            cls.validar(data, prefix)
        return data

    # Nombre de cada dato tal como se muestra al usuario.
    FIELD_LABELS = {
        "ncal": "Registro CAL",
        "apellidos": "Apellidos del familiar",
        "nombres": "Nombres del familiar",
        "titular_apellidos": "Apellidos del titular",
        "titular_nombres": "Nombres del titular",
        "parentesco": "Parentesco",
        "caducidad": "Caducidad",
    }

    @classmethod
    def faltantes(cls, raw: dict) -> list[str]:
        """Lista de lo que falta o esta mal para poder imprimir (vacia si todo esta listo)."""
        missing = []
        for key, label in cls.FIELD_LABELS.items():
            value = raw.get(key)
            text = str(value).strip() if value is not None else ""
            if not text:
                missing.append(label)
            elif key == "ncal" and not cls.normalizar_ncal(value).isdigit():
                missing.append(f"{label} (solo numeros)")
            elif key == "caducidad":
                try:
                    cls.normalizar_caducidad(value)
                except ValueError:
                    missing.append(f"{label} (fecha no valida, usa DD/MM/AAAA)")
        return missing

    @staticmethod
    def validar(data: PersonalData, prefix: str = "") -> None:
        if not data.ncal:
            raise ValueError(f"{prefix}El Registro CAL es obligatorio.")
        if not data.ncal.isdigit():
            raise ValueError(f"{prefix}El Registro CAL '{data.ncal}' solo debe contener numeros.")
        for value, label in ((data.apellidos, "Los apellidos del familiar son obligatorios."),
                             (data.nombres, "Los nombres del familiar son obligatorios."),
                             (data.titular_apellidos, "Los apellidos del titular son obligatorios."),
                             (data.titular_nombres, "Los nombres del titular son obligatorios."),
                             (data.parentesco, "El parentesco es obligatorio."),
                             (data.caducidad, "La fecha de caducidad es obligatoria.")):
            if not value:
                raise ValueError(f"{prefix}{label}")

    @staticmethod
    def normalizar_ncal(value) -> str:
        """Texto sin espacios; si es numerico se completa con ceros a 6 digitos."""
        if value is None:
            return ""
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        ncal = str(value).strip()
        return ncal.zfill(NCAL_DIGITS) if ncal.isdigit() else ncal

    @staticmethod
    def normalizar_nombre(value) -> str:
        return " ".join(str(value or "").split()).upper()

    @staticmethod
    def normalizar_impreso(value, prefix: str = "") -> bool:
        """SI/NO (tambien S, N, 1, 0, TRUE, FALSE). Vacio = NO."""
        if isinstance(value, bool):
            return value
        text = unicodedata.normalize("NFD", str(value if value is not None else "").strip().upper())
        text = "".join(char for char in text if unicodedata.category(char) != "Mn")
        if text in ("", "NO", "N", "0", "FALSE", "FALSO"):
            return False
        if text in ("SI", "S", "1", "TRUE", "VERDADERO", "X"):
            return True
        raise ValueError(f"{prefix}Impreso '{value}' debe ser SI o NO.")

    @staticmethod
    def normalizar_caducidad(value, prefix: str = "") -> str:
        """Acepta fecha de Excel, DD/MM/AAAA, DD-MM-AAAA o AAAA-MM-DD; devuelve AAAA-MM-DD."""
        if value is None:
            return ""
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        text = str(value).strip()
        if not text:
            return ""
        match = re.fullmatch(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", text)
        if match:
            day, month, year = (int(part) for part in match.groups())
        else:
            match = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T].*)?", text)
            if not match:
                raise ValueError(f"{prefix}La caducidad '{text}' debe tener el formato DD/MM/AAAA.")
            year, month, day = (int(part) for part in match.groups())
        try:
            return date(year, month, day).isoformat()
        except ValueError as exc:
            raise ValueError(f"{prefix}La caducidad '{text}' no es una fecha valida.") from exc

    @staticmethod
    def formato_entrada(iso_date: str) -> str:
        """AAAA-MM-DD -> DD/MM/AAAA (como se escribe en el formulario)."""
        return date.fromisoformat(iso_date).strftime("%d/%m/%Y") if iso_date else ""

    @staticmethod
    def formato_carnet(iso_date: str) -> str:
        """AAAA-MM-DD -> '22 OCT. 2028' (como se imprime en el carnet)."""
        value = date.fromisoformat(iso_date)
        return f"{value.day:02d} {MESES[value.month - 1]}. {value.year}"

    @classmethod
    def _resolve_columns(cls, header_row, headers: dict | None = None, required: bool = True) -> dict[str, int]:
        positions: dict[str, int] = {}
        for index, value in enumerate(header_row):
            if value is not None:
                positions.setdefault(cls._normalize_header(value), index)
        columns: dict[str, int] = {}
        for key, (official, aliases) in (headers or cls.HEADERS).items():
            matches = [positions[cls._normalize_header(alias)] for alias in aliases
                       if cls._normalize_header(alias) in positions]
            if matches:
                columns[key] = matches[0]
            elif required:
                raise ValueError(f"Fila 1, encabezados: falta la columna obligatoria '{official}'.")
        return columns

    @staticmethod
    def _normalize_header(value) -> str:
        text = unicodedata.normalize("NFD", str(value or "").casefold())
        return "".join(char for char in text if char.isalnum())

    @staticmethod
    def _value(values, index: int):
        return values[index] if index < len(values) else None
