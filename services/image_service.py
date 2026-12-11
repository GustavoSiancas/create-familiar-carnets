from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


class ImageService:
    # Las fotos se guardan como JPEG de este alto maximo (sobra para ~300 dpi en el carnet).
    PHOTO_MAX_SIZE = (800, 1000)

    @staticmethod
    def abrir_imagen(path: Path, scale: int = 1) -> Image.Image:
        image = Image.open(path).convert("RGBA")
        if scale != 1:
            image = image.resize((image.width * scale, image.height * scale), Image.Resampling.LANCZOS)
        return image

    @staticmethod
    def cargar_fuente(font_path: Path, font_size: float) -> ImageFont.FreeTypeFont:
        return ImageFont.truetype(str(font_path), font_size)

    @staticmethod
    def ancho_texto(text: str, font: ImageFont.FreeTypeFont, tracking: float = 0) -> float:
        """Ancho del texto; tracking suma (o resta) ese espacio entre cada par de letras."""
        return font.getlength(text) + tracking * max(len(text) - 1, 0)

    @classmethod
    def ajustar_fuente_a_ancho(
        cls,
        font_path: Path,
        text: str,
        max_width: float,
        max_font_size: float,
        min_font_size: float,
        tracking: float = 0,
    ) -> ImageFont.FreeTypeFont:
        size = max_font_size
        while size > min_font_size:
            font = cls.cargar_fuente(font_path, size)
            if cls.ancho_texto(text, font, tracking * size / max_font_size) <= max_width:
                return font
            size -= 0.5
        return cls.cargar_fuente(font_path, min_font_size)

    @staticmethod
    def _dibujar(draw: ImageDraw.ImageDraw, x: float, baseline_y: float, text: str,
                 font: ImageFont.FreeTypeFont, color: str, tracking: float) -> None:
        if not tracking:
            draw.text((x, baseline_y), text, fill=color, font=font, anchor="ls")
            return
        # Letra por letra: la posicion usa el ancho del prefijo, asi se conserva el kerning.
        for index, char in enumerate(text):
            draw.text((x + font.getlength(text[:index]) + index * tracking, baseline_y),
                      char, fill=color, font=font, anchor="ls")

    @classmethod
    def dibujar_texto_ajustado(
        cls,
        image: Image.Image,
        x: float,
        baseline_y: float,
        text: str,
        font: ImageFont.FreeTypeFont,
        color: str,
        max_width: int,
        tracking: float = 0,
    ) -> None:
        """Dibuja desde x sobre la linea base. Si excede max_width, se comprime
        solo en horizontal para no salirse del margen."""
        if not text:
            return
        width = cls.ancho_texto(text, font, tracking)
        if width <= max_width:
            cls._dibujar(ImageDraw.Draw(image), x, baseline_y, text, font, color, tracking)
            return

        left, top, _, bottom = font.getbbox(text, anchor="ls")
        layer = Image.new("RGBA", (int(width - left) + 2, bottom - top), (0, 0, 0, 0))
        cls._dibujar(ImageDraw.Draw(layer), -left, -top, text, font, color, tracking)
        layer = layer.resize((max_width, layer.height), Image.Resampling.LANCZOS)
        image.alpha_composite(layer, (round(x), round(baseline_y + top)))

    @staticmethod
    def preparar_foto(source: str | Path | bytes) -> bytes:
        """Abre una foto (archivo o bytes), corrige la orientacion EXIF y la
        devuelve como JPEG reducido, listo para guardar en la base de datos."""
        stream = BytesIO(source) if isinstance(source, bytes) else source
        try:
            with Image.open(stream) as original:
                photo = ImageOps.exif_transpose(original)
                photo = photo.convert("RGBA")
        except Exception as exc:
            raise ValueError(f"No se pudo abrir la foto: {exc}") from exc
        background = Image.new("RGB", photo.size, "white")
        background.paste(photo, mask=photo.getchannel("A"))
        background.thumbnail(ImageService.PHOTO_MAX_SIZE, Image.Resampling.LANCZOS)
        output = BytesIO()
        background.save(output, format="JPEG", quality=92)
        return output.getvalue()

    @staticmethod
    def colocar_foto(image: Image.Image, photo_bytes: bytes, box: tuple[int, int, int, int]) -> None:
        """Recorta la foto al tamano del recuadro (sin deformarla) y la pega dentro."""
        left, top, right, bottom = box
        with Image.open(BytesIO(photo_bytes)) as source:
            # Recorte centrado en horizontal y algo alto en vertical: conserva la cabeza.
            photo = ImageOps.fit(source.convert("RGB"), (right - left, bottom - top),
                                 Image.Resampling.LANCZOS, centering=(0.5, 0.3))
        image.paste(photo, (left, top))
