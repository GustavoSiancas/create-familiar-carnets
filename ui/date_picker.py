import calendar
from datetime import date

import customtkinter as ctk
from PIL import Image, ImageDraw

from models.constants import APP_ICON_PATH

MESES_LARGOS = ("Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
                "Agosto", "Setiembre", "Octubre", "Noviembre", "Diciembre")
DIAS = ("LU", "MA", "MI", "JU", "VI", "SA", "DO")
SELECTED_COLOR = ("#1F6AA5", "#1F6AA5")
TODAY_BORDER = "#FACC15"


def add_years(value: date, years: int) -> date:
    """Suma años; el 29 de febrero pasa al 28 si el año destino no es bisiesto."""
    try:
        return value.replace(year=value.year + years)
    except ValueError:
        return value.replace(year=value.year + years, day=28)


def month_grid(year: int, month: int) -> list[list[int]]:
    """Semanas de lunes a domingo; 0 marca los dias de otros meses."""
    weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(year, month)
    while len(weeks) < 6:
        weeks.append([0] * 7)
    return weeks


def calendar_icon(size: int = 40) -> ctk.CTkImage:
    image = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((4, 8, 44, 44), radius=6, fill="white")
    draw.rounded_rectangle((4, 8, 44, 20), radius=6, fill="#0B3A75")
    draw.rectangle((4, 15, 44, 20), fill="#0B3A75")
    for x in (14, 34):
        draw.rounded_rectangle((x - 3, 3, x + 3, 13), radius=2, fill="#0B3A75")
    for row in range(3):
        for col in range(4):
            x, y = 9 + col * 9, 24 + row * 6
            draw.rectangle((x, y, x + 5, y + 3), fill="#1E73C8")
    return ctk.CTkImage(light_image=image, dark_image=image, size=(size // 2, size // 2))


class DatePicker(ctk.CTkToplevel):
    """Calendario emergente: elige mes y año, toca un dia o usa un atajo de años."""

    def __init__(self, master, anchor, initial: date | None, command, today: date | None = None):
        super().__init__(master)
        self.command = command
        self.today = today or date.today()
        self.selected = initial
        start = initial or self.today
        self.year, self.month = start.year, start.month

        self.title("Fecha de caducidad")
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.bind("<Escape>", lambda _event: self.destroy())
        if APP_ICON_PATH.exists():
            # CTkToplevel pone su propio icono a los ~200 ms; se reemplaza despues.
            self.after(250, lambda: self.winfo_exists() and self.iconbitmap(str(APP_ICON_PATH)))

        body = ctk.CTkFrame(self, corner_radius=0)
        body.pack(fill="both", expand=True)

        header = ctk.CTkFrame(body, fg_color="transparent")
        header.grid(row=0, column=0, padx=10, pady=(10, 4), sticky="ew")
        header.grid_columnconfigure(2, weight=1)
        ctk.CTkButton(header, text="<", width=32, command=lambda: self._move(-1)).grid(row=0, column=0)
        self.month_menu = ctk.CTkOptionMenu(header, values=list(MESES_LARGOS), width=120,
                                            command=self._month_chosen)
        self.month_menu.grid(row=0, column=1, padx=(6, 4))
        years = [str(y) for y in range(self.today.year - 2, self.today.year + 21)]
        if str(self.year) not in years:
            years = sorted(set(years) | {str(self.year)}, key=int)
        self.year_menu = ctk.CTkOptionMenu(header, values=years, width=84, command=self._year_chosen)
        self.year_menu.grid(row=0, column=2, padx=(4, 6), sticky="w")
        ctk.CTkButton(header, text=">", width=32, command=lambda: self._move(1)).grid(row=0, column=3)

        grid = ctk.CTkFrame(body, fg_color="transparent")
        grid.grid(row=1, column=0, padx=10, pady=4)
        for col, name in enumerate(DIAS):
            ctk.CTkLabel(grid, text=name, width=38, font=ctk.CTkFont(size=12, weight="bold"),
                         text_color=("gray35", "gray70")).grid(row=0, column=col, pady=(0, 2))
        self.day_buttons: list[list[ctk.CTkButton]] = []
        for row in range(6):
            buttons = []
            for col in range(7):
                button = ctk.CTkButton(grid, text="", width=38, height=30, corner_radius=6)
                button.grid(row=row + 1, column=col, padx=1, pady=1)
                buttons.append(button)
            self.day_buttons.append(buttons)

        shortcuts = ctk.CTkFrame(body, fg_color="transparent")
        shortcuts.grid(row=2, column=0, padx=10, pady=(6, 10), sticky="ew")
        ctk.CTkLabel(shortcuts, text="Desde hoy:").pack(side="left", padx=(0, 6))
        for years_ahead in (1, 2, 3, 5):
            ctk.CTkButton(
                shortcuts, text=f"+{years_ahead} año" + ("s" if years_ahead > 1 else ""), width=62,
                fg_color="#217346", hover_color="#185C37",
                command=lambda n=years_ahead: self._choose(add_years(self.today, n)),
            ).pack(side="left", padx=2)

        self._render()
        self._place_near(anchor)
        self.after(50, self._grab)

    def _grab(self):
        try:
            self.grab_set()
            self.focus_force()
        except Exception:
            pass

    def _place_near(self, anchor):
        self.update_idletasks()
        x = anchor.winfo_rootx()
        y = anchor.winfo_rooty() + anchor.winfo_height() + 4
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        width, height = self.winfo_reqwidth(), self.winfo_reqheight()
        if y + height > screen_h - 40:
            y = max(0, anchor.winfo_rooty() - height - 4)
        x = max(0, min(x, screen_w - width - 10))
        self.geometry(f"+{x}+{y}")

    def _move(self, months: int):
        index = self.year * 12 + (self.month - 1) + months
        self.year, self.month = divmod(index, 12)
        self.month += 1
        self._render()

    def _month_chosen(self, name: str):
        self.month = MESES_LARGOS.index(name) + 1
        self._render()

    def _year_chosen(self, value: str):
        self.year = int(value)
        self._render()

    def _render(self):
        self.month_menu.set(MESES_LARGOS[self.month - 1])
        self.year_menu.set(str(self.year))
        default_fg = ctk.ThemeManager.theme["CTkButton"]["fg_color"]
        for week, buttons in zip(month_grid(self.year, self.month), self.day_buttons):
            for day, button in zip(week, buttons):
                if day == 0:
                    button.configure(text="", state="disabled", fg_color="transparent", border_width=0)
                    continue
                current = date(self.year, self.month, day)
                is_selected = current == self.selected
                button.configure(
                    text=str(day), state="normal",
                    fg_color=SELECTED_COLOR if is_selected else ("gray92", "gray25"),
                    text_color=("white", "white") if is_selected else ("gray10", "gray90"),
                    hover_color=default_fg,
                    border_width=2 if current == self.today else 0,
                    border_color=TODAY_BORDER,
                    command=lambda value=current: self._choose(value),
                )

    def _choose(self, value: date):
        self.command(value)
        self.destroy()
