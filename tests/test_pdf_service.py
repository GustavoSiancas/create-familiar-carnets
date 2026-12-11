import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from reportlab.lib.units import mm

from services.pdf_service import PdfService

SIZE = (1004, 650)


class PdfServiceTest(unittest.TestCase):
    def check_pages(self, pdf, page_size, front):
        self.assertEqual(pdf.drawImage.call_count, 2)
        self.assertEqual(pdf.showPage.call_count, 2)
        for call in pdf.drawImage.call_args_list:
            self.assertEqual(call.args[1:], (0, 0))
            self.assertEqual(call.args[0].getSize(), front.size)
            self.assertEqual(call.kwargs["width"], page_size[0])
            self.assertEqual(call.kwargs["height"], page_size[1])
            self.assertFalse(call.kwargs["preserveAspectRatio"])

    def test_landscape_front_and_back_fill_exact_card_size(self):
        with tempfile.TemporaryDirectory() as folder:
            back_path = Path(folder) / "back.png"
            Image.new("RGB", SIZE, "blue").save(back_path)
            front = Image.new("RGB", SIZE, "red")
            for back in (back_path, Image.new("RGB", SIZE, "blue")):
                with self.subTest(back=type(back).__name__), patch("services.pdf_service.canvas.Canvas") as canvas:
                    PdfService.generate_pdf(front, back, folder, "card.pdf")
                    page_size = canvas.call_args.kwargs["pagesize"]
                    self.assertAlmostEqual(page_size[0] / mm, 85.60)
                    self.assertAlmostEqual(page_size[1] / mm, 53.98)
                    pdf = canvas.return_value
                    pdf.setViewerPreference.assert_called_once_with("PrintScaling", "None")
                    self.check_pages(pdf, page_size, front)
                    self.assertEqual(pdf.drawImage.call_args_list[1].args[0].getRGBData()[:3], b"\x00\x00\xff")
                    pdf.save.assert_called_once()

    def test_without_back_image_second_page_is_blank_white(self):
        with tempfile.TemporaryDirectory() as folder:
            front = Image.new("RGB", SIZE, "red")
            with patch("services.pdf_service.canvas.Canvas") as canvas:
                PdfService.generate_pdf(front, None, folder, "card.pdf")
                pdf = canvas.return_value
                self.check_pages(pdf, canvas.call_args.kwargs["pagesize"], front)
                back = pdf.drawImage.call_args_list[1].args[0]
                self.assertEqual(set(back.getRGBData()), {255})
