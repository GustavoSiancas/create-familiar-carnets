import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tests.factories import familiar
from ui.main_window import MainWindow


class PersonalSaveConfirmationTest(unittest.TestCase):
    def make_window(self, selected):
        window = SimpleNamespace(
            _selected_ncal=selected,
            _personal_by_label={"Ana": familiar("000001")},
            _collect_carnet_data=Mock(return_value=familiar("000002", foto=b"jpeg")),
            personal_repository=Mock(),
            _refresh_personal=Mock(), _last_carnet_image=None, _update_print_availability=Mock(),
        )
        window._find_selected = lambda: MainWindow._find_selected(window)
        return window

    @patch("ui.main_window.messagebox")
    def test_new_person_saves_without_confirmation(self, messages):
        window = self.make_window(None)
        MainWindow._on_save(window)
        messages.askyesno.assert_not_called()
        saved, original = window.personal_repository.guardar_persona.call_args.args
        self.assertEqual((saved, original), (familiar("000002"), None))
        self.assertEqual(saved.foto, b"jpeg")

    @patch("ui.main_window.messagebox")
    def test_cancel_keeps_existing_person_and_form(self, messages):
        window = self.make_window("000001")
        messages.askyesno.return_value = False
        MainWindow._on_save(window)
        window.personal_repository.guardar_persona.assert_not_called()
        window._collect_carnet_data.assert_not_called()
        window._refresh_personal.assert_not_called()
        self.assertEqual(window._selected_ncal, "000001")

    @patch("ui.main_window.messagebox")
    def test_confirmation_updates_original_person(self, messages):
        window = self.make_window("000001")
        messages.askyesno.return_value = True
        MainWindow._on_save(window)
        messages.askyesno.assert_called_once()
        self.assertIn("(Reg. 000001)", messages.askyesno.call_args.args[1])
        window.personal_repository.guardar_persona.assert_called_once_with(familiar("000002"), "000001")
        self.assertEqual(window._selected_ncal, "000002")

    @patch("ui.main_window.messagebox")
    def test_invalid_form_warns_without_saving(self, messages):
        window = self.make_window(None)
        window._collect_carnet_data.side_effect = ValueError("La fecha de caducidad es obligatoria.")
        MainWindow._on_save(window)
        messages.showwarning.assert_called_once()
        window.personal_repository.guardar_persona.assert_not_called()
