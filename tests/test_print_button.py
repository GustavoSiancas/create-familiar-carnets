from pathlib import Path
from queue import Queue
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from tests.factories import familiar
from ui.main_window import FIELDS, MainWindow

COMPLETE = {"ncal": "1006777", "apellidos": "PEREZ", "nombres": "ANA", "titular_apellidos": "PEREZ",
            "titular_nombres": "JUAN", "parentesco": "HIJA", "caducidad": "22/10/2028"}


class Entry:
    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class PrintButtonTest(unittest.TestCase):
    def window(self, complete=True):
        values = {key: Entry(COMPLETE[key] if complete else "") for key, _ in FIELDS}
        window = SimpleNamespace(
            _print_pending=False, _value_entries=values, impreso_selector=Entry("NO"),
            _print_results=Queue(), print_button=Mock(), print_status=Mock(),
            after=Mock(), _check_print_result=Mock(), _collect_carnet_data=Mock(return_value=familiar()),
            _build_carnet=Mock(return_value=Image.new("RGB", (1004, 650), "white")),
            _get_back_image=Mock(return_value=Image.new("RGB", (1004, 650), "blue")),
            _update_preview=Mock(), _update_print_availability=Mock(), _last_carnet_image=None,
            _selected_ncal="1006777", personal_repository=Mock(), _refresh_personal=Mock(),
        )
        for name in ("_raw_form", "_missing_fields", "_can_print_current", "_mark_printed"):
            setattr(window, name, getattr(MainWindow, name).__get__(window))
        window._missing_message = MainWindow._missing_message
        return window

    def test_lists_exactly_what_is_missing(self):
        window = self.window()
        self.assertEqual(window._missing_fields(), [])
        window._value_entries["ncal"].value = "12A"
        window._value_entries["parentesco"].value = "  "
        window._value_entries["caducidad"].value = "31/02/2028"
        self.assertEqual(window._missing_fields(), [
            "Registro CAL (solo numeros)", "Parentesco", "Caducidad (fecha no valida, usa DD/MM/AAAA)"])
        self.assertEqual(len(self.window(complete=False)._missing_fields()), len(FIELDS))

    @patch("ui.main_window.messagebox")
    @patch("ui.main_window.Thread")
    @patch("ui.main_window.PdfService")
    def test_incomplete_warns_with_missing_list_and_never_prints(self, pdf, thread, messages):
        window = self.window()
        window._value_entries["nombres"].value = ""
        window._value_entries["caducidad"].value = ""
        MainWindow._on_print_pdf(window)
        title, text = messages.showwarning.call_args.args
        self.assertIn("Faltan datos", title)
        self.assertIn("Nombres del familiar", text)
        self.assertIn("Caducidad", text)
        self.assertNotIn("Registro CAL", text)
        pdf.generate_pdf.assert_not_called()
        thread.assert_not_called()

        window = self.window()
        window._print_pending = True
        MainWindow._on_print_pdf(window)
        pdf.generate_pdf.assert_not_called()

    @patch("ui.main_window.Thread")
    @patch("ui.main_window.ZebraPrinterService")
    @patch("ui.main_window.PdfService")
    def test_print_sends_pdf_and_marks_saved_person_as_printed(self, pdf, service, thread):
        window = self.window()
        service.return_value.print_pdf.return_value = 10
        created = []
        thread.side_effect = lambda **kwargs: SimpleNamespace(start=kwargs["target"])
        pdf.generate_pdf.side_effect = lambda **kwargs: created.append(
            Path(kwargs["output_folder"]) / kwargs["filename"])
        with patch("ui.main_window.tempfile.gettempdir", return_value="C:/temporary"):
            MainWindow._on_print_pdf(window)
        self.assertEqual(len(created), 1)
        self.assertIs(pdf.generate_pdf.call_args.kwargs["front_image"], window._last_carnet_image)
        self.assertIs(pdf.generate_pdf.call_args.kwargs["back_image"], window._get_back_image.return_value)
        service.return_value.print_pdf.assert_called_once_with(created[0])
        self.assertTrue(created[0].name.startswith("carnet-zebra-"))

        MainWindow._check_print_result(window)
        self.assertFalse(window._print_pending)
        self.assertEqual(window.impreso_selector.get(), "SI")
        window.personal_repository.marcar_impreso.assert_called_once_with("1006777")
        self.assertIn("Marcado como impreso", window.print_status.configure.call_args.kwargs["text"])

    def test_failed_print_does_not_mark(self):
        window = self.window()
        window._print_results.put((False, "Sin impresora", "1006777"))
        MainWindow._check_print_result(window)
        self.assertEqual(window.impreso_selector.get(), "NO")
        window.personal_repository.marcar_impreso.assert_not_called()

    def test_unsaved_person_is_marked_only_in_form(self):
        window = self.window()
        window._selected_ncal = None
        message = window._mark_printed("1006777")
        self.assertEqual(window.impreso_selector.get(), "SI")
        window.personal_repository.marcar_impreso.assert_not_called()
        self.assertIn("Guarda", message)
