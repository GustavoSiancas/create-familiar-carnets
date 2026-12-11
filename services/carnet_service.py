from pathlib import Path

from PIL import Image

from models.constants import (
    BACK_TEMPLATE_PATH,
    FONTS_DIR,
    FRONT_TEMPLATE_PATH,
    MIN_FONT_SIZE,
    PHOTO_BOX,
    RENDER_SCALE,
    TEXT_MAX_X,
    TEXT_STYLES,
)
from services.image_service import ImageService
from services.personal_service import PersonalData, PersonalService


class CarnetService:
    def generar_carnet(self, data: PersonalData, validar: bool = True) -> Image.Image:
        """Frente del carnet: plantilla ampliada RENDER_SCALE veces con foto y datos.

        Con validar=False (vista previa) dibuja solo lo que haya; los campos vacios se omiten."""
        if validar:
            PersonalService.validar(data)
        scale = RENDER_SCALE
        carnet = ImageService.abrir_imagen(self._resolve_asset(FRONT_TEMPLATE_PATH), scale)

        if data.foto:
            ImageService.colocar_foto(carnet, data.foto, tuple(v * scale for v in PHOTO_BOX))

        textos = {
            "titular": (data.titular_apellidos, data.titular_nombres),
            "registro": (data.ncal,),
            "caducidad": (PersonalService.formato_carnet(data.caducidad) if data.caducidad else "",),
            "familiar": (data.apellidos, data.nombres),
            "parentesco": (data.parentesco,),
        }
        for key, lines in textos.items():
            style = TEXT_STYLES[key]
            font_path = self._resolve_asset(FONTS_DIR / style.font_file)
            max_width = (TEXT_MAX_X - style.x) * scale
            tracking = style.tracking * scale
            for text, baseline in zip(lines, style.baselines):
                font = ImageService.ajustar_fuente_a_ancho(
                    font_path, text, max_width, style.font_size * scale, MIN_FONT_SIZE * scale, tracking
                )
                # Si la fuente se achico, el espaciado se reduce en la misma proporcion.
                ImageService.dibujar_texto_ajustado(
                    carnet, style.x * scale, baseline * scale, text, font, style.color, max_width,
                    tracking * font.size / (style.font_size * scale),
                )
        return carnet

    def generar_reverso(self) -> Image.Image:
        """Reverso fijo, ampliado igual que el frente."""
        return ImageService.abrir_imagen(self._resolve_asset(BACK_TEMPLATE_PATH), RENDER_SCALE)

    @staticmethod
    def _resolve_asset(path: Path) -> Path:
        if path.exists():
            return path
        raise FileNotFoundError(f"No se encontro el archivo requerido: {path}")
