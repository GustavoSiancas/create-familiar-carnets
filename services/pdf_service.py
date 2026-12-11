from pathlib import Path
from io import BytesIO

from PIL import Image
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas


class PdfService:
    # Carnet CR80 de 85.60 x 53.98 mm en orientacion horizontal.
    PAGE_W, PAGE_H = 85.60 * mm, 53.98 * mm

    @classmethod
    def generate_pdf(
        cls,
        front_image: Image.Image,
        back_image: Image.Image | str | Path | None = None,
        output_folder: str | Path = "output",
        filename: str | None = None,
    ) -> str:
        """Frente y reverso; sin imagen de reverso, la segunda pagina va en blanco."""
        output_folder_path = Path(output_folder)
        output_folder_path.mkdir(parents=True, exist_ok=True)

        if filename is None:
            filename = "carnet.pdf"

        output_path = output_folder_path / filename
        pdf = canvas.Canvas(str(output_path), pagesize=(cls.PAGE_W, cls.PAGE_H))
        pdf.setViewerPreference("PrintScaling", "None")

        cls._add_page(pdf, front_image)
        if back_image is None:
            cls._add_page(pdf, Image.new("RGB", front_image.size, "white"))
        elif isinstance(back_image, Image.Image):
            cls._add_page(pdf, back_image)
        else:
            cls._add_page(pdf, Path(back_image))

        pdf.save()
        return str(output_path)

    @classmethod
    def _add_page(cls, pdf: canvas.Canvas, image_source: Image.Image | Path) -> None:
        if isinstance(image_source, Image.Image):
            img = image_source.convert("RGBA")
        else:
            with Image.open(image_source) as source:
                img = source.convert("RGBA")

        image_stream = BytesIO()
        img.save(image_stream, format="PNG")
        image_stream.seek(0)
        pdf.drawImage(
            ImageReader(image_stream),
            0,
            0,
            width=cls.PAGE_W,
            height=cls.PAGE_H,
            preserveAspectRatio=False,
            mask="auto",
        )
        pdf.showPage()
