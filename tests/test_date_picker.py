import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import customtkinter as ctk

from ui.date_picker import DatePicker, add_years, month_grid
from ui.main_window import MainWindow


class DatePickerLogicTest(unittest.TestCase):
    def test_add_years_handles_leap_day(self):
        self.assertEqual(add_years(date(2026, 12, 11), 2), date(2028, 12, 11))
        self.assertEqual(add_years(date(2028, 2, 29), 1), date(2029, 2, 28))

    def test_month_grid_starts_on_monday_with_six_weeks(self):
        weeks = month_grid(2026, 12)  # 1 de diciembre de 2026 es martes
        self.assertEqual(len(weeks), 6)
        self.assertEqual(weeks[0][:2], [0, 1])
        self.assertEqual(max(max(week) for week in weeks), 31)

    def test_chosen_date_fills_entry_as_dd_mm_yyyy(self):
        window = SimpleNamespace(_set_entry_value=Mock(), _update_print_availability=Mock(),
                                 _refresh_preview_if_shown=Mock())
        MainWindow._date_chosen(window, date(2028, 10, 22))
        window._set_entry_value.assert_called_once_with("caducidad", "22/10/2028")
        window._refresh_preview_if_shown.assert_called_once()


class DatePickerWidgetTest(unittest.TestCase):
    def test_navigation_day_click_and_shortcut(self):
        root = ctk.CTk()
        root.withdraw()
        try:
            chosen = []
            picker = DatePicker(root, root, date(2028, 10, 22), chosen.append, today=date(2026, 12, 11))
            self.assertEqual((picker.month_menu.get(), picker.year_menu.get()), ("Octubre", "2028"))
            picker._move(3)
            self.assertEqual((picker.month_menu.get(), picker.year_menu.get()), ("Enero", "2029"))
            first_day = next(b for row in picker.day_buttons for b in row if b.cget("text") == "1")
            first_day.invoke()
            self.assertEqual(chosen, [date(2029, 1, 1)])

            picker = DatePicker(root, root, None, chosen.append, today=date(2026, 12, 11))
            picker._choose(add_years(picker.today, 2))
            self.assertEqual(chosen[-1], date(2028, 12, 11))
        finally:
            # Deja correr los temporizadores internos de CTkToplevel antes de cerrar Tk.
            root.after(400, root.quit)
            root.mainloop()
            root.destroy()
