from dataclasses import dataclass
from pathlib import Path
from typing import Final
import sys

if getattr(sys, "frozen", False):
    # Ejecutándose como .exe
    BASE_DIR = Path(sys._MEIPASS)
else:
    # Ejecutándose con Python
    BASE_DIR = Path(__file__).resolve().parent.parent

ASSETS_DIR: Final[Path] = BASE_DIR / "assets"
FONTS_DIR: Final[Path] = ASSETS_DIR / "fonts"

FRONT_TEMPLATE_PATH: Final[Path] = ASSETS_DIR / "front.jpg"
BACK_TEMPLATE_PATH: Final[Path] = ASSETS_DIR / "back.jpg"
APP_ICON_PATH: Final[Path] = ASSETS_DIR / "app.ico"

NCAL_DIGITS: Final[int] = 6

# Las plantillas miden 502 x 325 px (CR80 horizontal a ~150 dpi). Se amplian
# RENDER_SCALE veces antes de escribir, para que el texto salga nitido a ~300 dpi.
# Todas las coordenadas siguientes estan en pixeles de la plantilla original.
TEMPLATE_SIZE: Final[tuple[int, int]] = (502, 325)
RENDER_SCALE: Final[int] = 2

# Interior blanco del recuadro de la foto (sin el borde negro).
PHOTO_BOX: Final[tuple[int, int, int, int]] = (38, 100, 195, 285)

# Margen derecho comun: ningun texto pasa de esta x.
TEXT_MAX_X: Final[int] = 490
MIN_FONT_SIZE: Final[float] = 8


@dataclass(frozen=True)
class TextStyle:
    x: int
    baselines: tuple[float, ...]
    font_file: str
    font_size: float
    color: str
    tracking: float = 0  # espacio extra entre letras, en px de la plantilla (negativo = mas juntas)


# Fuente, tamano y espaciado ajustados pixel a pixel contra assets/example.jpg.
TEXT_STYLES: Final[dict[str, TextStyle]] = {
    # Debajo de "TITULAR": linea 1 apellidos, linea 2 nombres.
    "titular": TextStyle(217, (140, 154), "Montserrat-SemiBold.ttf", 15, "#000000", -0.75),
    # A la derecha de los ":" ya impresos en la plantilla; mismo peso que las etiquetas.
    "registro": TextStyle(362, (180,), "Montserrat-Bold.ttf", 15.5, "#000000", -1.25),
    "caducidad": TextStyle(362, (204.5,), "Montserrat-Bold.ttf", 15.5, "#000000", -1.25),
    # Nombre del familiar en azul: linea 1 apellidos, linea 2 nombres.
    "familiar": TextStyle(243, (238.5, 258.5), "Montserrat-ExtraBold.ttf", 20, "#004F9E", -0.75),
    # Sobre la banda azul, a la derecha de "PARENTESCO:".
    "parentesco": TextStyle(332, (298,), "Montserrat-Bold.ttf", 14.5, "#FFFFFF"),
}
