from datetime import date
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
import tempfile
from io import BytesIO
from uuid import uuid4
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageOps

from ui.date_picker import DatePicker, calendar_icon
from ui.worker_search import WorkerSearch
from ui.preview_label import PreviewLabel

from models.constants import APP_ICON_PATH
from services.carnet_service import CarnetService
from services.image_service import ImageService
from services.personal_service import PersonalData, PersonalService
from services.personal_repository import PersonalRepository
from services.personal_export_service import PersonalExportService
from services.pdf_service import PdfService
from services.zebra_printer_service import ZebraPrinterService

# (clave, etiqueta) de los campos del formulario, en orden.
FIELDS = (
    ("ncal", "Registro CAL"),
    ("apellidos", "Apellidos del familiar"),
    ("nombres", "Nombres del familiar"),
    ("titular_apellidos", "Apellidos del titular"),
    ("titular_nombres", "Nombres del titular"),
    ("parentesco", "Parentesco"),
    ("caducidad", "Caducidad"),
)
UPPERCASE_FIELDS = {"apellidos", "nombres", "titular_apellidos", "titular_nombres", "parentesco"}
PARENTESCOS = ["CÓNYUGE", "CONVIVIENTE", "HIJO", "HIJA", "PADRE", "MADRE"]
PREVIEW_SIZE = (460, 298)


class MainWindow(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        self.title("Generacion de Carnet Familiar")
        if APP_ICON_PATH.exists():
            self.iconbitmap(str(APP_ICON_PATH))
        self.geometry("1280x860")
        self.minsize(1150, 780)

        self.carnet_service = CarnetService()
        self._last_carnet_image: Image.Image | None = None
        self._back_image: Image.Image | None = None
        self._preview_ctk_image: ctk.CTkImage | None = None
        self._back_ctk_image: ctk.CTkImage | None = None
        self._photo_ctk_image: ctk.CTkImage | None = None
        self._current_photo: bytes | None = None
        self._personal_by_label: dict[str, PersonalData] = {}
        self._selected_ncal: str | None = None
        self._print_pending = False
        self._print_results = Queue()

        self._value_entries: dict[str, ctk.CTkEntry | ctk.CTkComboBox] = {}

        self._build_layout()
        self.personal_repository: PersonalRepository | None = None
        try:
            self.personal_repository = PersonalRepository()
            self._refresh_personal()
        except Exception as exc:
            messagebox.showerror("Base de datos", f"No se pudo abrir la base de datos de familiares: {exc}")

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        container = ctk.CTkFrame(self, corner_radius=16)
        container.grid(row=0, column=0, padx=20, pady=20, sticky="nsew")
        container.grid_columnconfigure(0, weight=1)
        container.grid_columnconfigure(1, weight=0)
        container.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(container, fg_color="transparent")
        header.grid(row=0, column=0, padx=20, pady=(20, 12), sticky="ew")
        header.grid_columnconfigure(1, weight=1)

        title = ctk.CTkLabel(
            header,
            text="Generador de Carnet Familiar",
            font=ctk.CTkFont(size=30, weight="bold"),
        )
        title.grid(row=0, column=0, sticky="w")

        subtitle = ctk.CTkLabel(
            header,
            text="Completa los datos del familiar y del titular, carga su foto y genera el carnet.",
            text_color=("gray30", "gray70"),
            font=ctk.CTkFont(size=14),
        )
        subtitle.grid(row=1, column=0, sticky="w", pady=(4, 0))

        excel_icon = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
        draw = ImageDraw.Draw(excel_icon)
        draw.rounded_rectangle((14, 4, 45, 44), radius=3, fill="white")
        for y in (14, 24, 34):
            draw.line((29, y, 41, y), fill="#217346", width=2)
        draw.rectangle((1, 12, 27, 38), fill="#185C37")
        draw.line((8, 18, 20, 32), fill="white", width=4)
        draw.line((20, 18, 8, 32), fill="white", width=4)
        self._excel_icon = ctk.CTkImage(light_image=excel_icon, dark_image=excel_icon, size=(24, 24))
        top_actions = ctk.CTkFrame(container, fg_color="transparent")
        top_actions.grid(row=0, column=1, padx=20, pady=(20, 12), sticky="ew")
        top_actions.grid_columnconfigure(0, weight=1)
        export_button = ctk.CTkButton(
            top_actions, text="EXPORTAR DATA", image=self._excel_icon,
            command=self._export_personal, fg_color="#217346", hover_color="#185C37",
            text_color="white", height=38,
        )
        export_button.grid(row=0, column=0, padx=(0, 8), sticky="e")
        self.print_button = ctk.CTkButton(
            top_actions, text="IMPRIMIR", command=self._on_print_pdf, height=38,
        )
        self.print_button.grid(row=0, column=1, sticky="e")
        self.print_status = ctk.CTkLabel(top_actions, text="", anchor="e", wraplength=440)
        self.print_status.grid(row=1, column=0, columnspan=2, sticky="ew")

        personal_frame = ctk.CTkFrame(container)
        personal_frame.grid(row=1, column=0, padx=20, pady=(0, 10), sticky="ew")
        personal_frame.grid_columnconfigure(1, weight=1)

        load_personal_button = ctk.CTkButton(
            personal_frame,
            text="CARGAR AL SISTEMA",
            command=self._load_personal,
            width=190,
        )
        load_personal_button.grid(row=0, column=0, padx=12, pady=12, sticky="w")

        self.personal_selector = WorkerSearch(
            personal_frame,
            values=["Sin familiares guardados"],
            command=self._select_worker,
            search=self._search_personal,
            state="disabled",
        )
        self.personal_selector.grid(row=0, column=1, padx=12, pady=12, sticky="ew")

        table_frame = ctk.CTkFrame(container, corner_radius=12)
        table_frame.grid(row=2, column=0, padx=(20, 10), pady=10, sticky="new")
        table_frame.grid_columnconfigure(1, weight=1)

        headers = ["Campo", "Valor"]
        for col, header_text in enumerate(headers):
            ctk.CTkLabel(
                table_frame,
                text=header_text,
                font=ctk.CTkFont(size=14, weight="bold"),
            ).grid(row=0, column=col, padx=8, pady=(8, 8), sticky="w")

        delete_button = ctk.CTkButton(
            table_frame,
            text="X",
            command=self._on_delete,
            width=36,
            fg_color="#DC2626",
            hover_color="#B91C1C",
            text_color="white",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        delete_button.grid(row=0, column=1, padx=8, pady=(8, 8), sticky="e")

        for row, (key, label) in enumerate(FIELDS, start=1):
            self._create_text_row(table_frame, row, key, label)
        self._create_impreso_row(table_frame, len(FIELDS) + 1)
        self._create_photo_row(table_frame, len(FIELDS) + 2)

        actions = ctk.CTkFrame(container, fg_color="transparent")
        actions.grid(row=3, column=0, padx=(20, 10), pady=(6, 20), sticky="ew")
        actions.grid_columnconfigure(0, weight=1)
        actions.grid_columnconfigure(1, weight=1)
        actions.grid_columnconfigure(2, weight=1)

        preview_button = ctk.CTkButton(
            actions,
            text="PREVIEW",
            command=self._on_preview,
            height=46,
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        preview_button.grid(row=0, column=0, padx=(0, 8), sticky="ew")

        save_button = ctk.CTkButton(
            actions,
            text="GUARDAR",
            command=self._on_save,
            fg_color="#FACC15",
            hover_color="#EAB308",
            text_color="#1A1A1A",
            height=46,
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        save_button.grid(row=0, column=1, padx=8, sticky="ew")

        pdf_button = ctk.CTkButton(
            actions,
            text="GENERAR PDF",
            command=self._on_generate_pdf,
            height=46,
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        pdf_button.grid(row=0, column=2, padx=(8, 0), sticky="ew")

        preview_frame = ctk.CTkFrame(container, corner_radius=12)
        preview_frame.grid(row=1, column=1, rowspan=3, padx=(10, 20), pady=(0, 20), sticky="nsew")
        preview_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            preview_frame, text="Vista previa - Frente", font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, padx=12, pady=(12, 4), sticky="w")
        self.preview_label = PreviewLabel(
            preview_frame, text="Sin vista previa",
            width=PREVIEW_SIZE[0], height=PREVIEW_SIZE[1], corner_radius=10,
        )
        self.preview_label.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="n")

        ctk.CTkLabel(
            preview_frame, text="Reverso", font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=2, column=0, padx=12, pady=(4, 4), sticky="w")
        self.back_preview_label = PreviewLabel(
            preview_frame, text="Sin reverso",
            width=PREVIEW_SIZE[0], height=PREVIEW_SIZE[1], corner_radius=10,
        )
        self.back_preview_label.grid(row=3, column=0, padx=12, pady=(0, 12), sticky="n")
        self._show_back_preview()
        self._on_preview()
        self._update_print_availability()

    def _create_text_row(self, parent: ctk.CTkFrame, row: int, key: str, label: str) -> None:
        ctk.CTkLabel(parent, text=label).grid(row=row, column=0, padx=8, pady=6, sticky="w")

        if key == "parentesco":
            value_entry = ctk.CTkComboBox(parent, values=PARENTESCOS, command=self._update_print_availability)
            value_entry.set("")
            typing_widget = value_entry._entry
        elif key == "caducidad":
            # Campo de texto (se puede escribir DD/MM/AAAA) + boton que abre el calendario.
            date_frame = ctk.CTkFrame(parent, fg_color="transparent")
            date_frame.grid(row=row, column=1, padx=8, pady=6, sticky="ew")
            date_frame.grid_columnconfigure(0, weight=1)
            value_entry = ctk.CTkEntry(date_frame, placeholder_text="DD/MM/AAAA")
            value_entry.grid(row=0, column=0, sticky="ew")
            self._calendar_icon = calendar_icon()
            self.date_button = ctk.CTkButton(
                date_frame, text="Elegir fecha", image=self._calendar_icon, width=130,
                command=self._open_date_picker,
            )
            self.date_button.grid(row=0, column=1, padx=(6, 0))
            typing_widget = value_entry
        else:
            value_entry = ctk.CTkEntry(parent, placeholder_text=f"Ingresa {label.lower()}")
            typing_widget = value_entry
        if key != "caducidad":
            value_entry.grid(row=row, column=1, padx=8, pady=6, sticky="ew")
        if key in UPPERCASE_FIELDS:
            typing_widget.bind("<KeyPress>", self._insert_uppercase, add="+")
            typing_widget.bind("<KeyRelease>", self._force_uppercase, add="+")
        self._value_entries[key] = value_entry
        typing_widget.bind("<KeyRelease>", self._update_print_availability, add="+")
        if key == "ncal":
            typing_widget.bind("<FocusOut>", self._format_ncal_entry, add="+")
        if key == "caducidad":
            typing_widget.bind("<FocusOut>", self._format_caducidad_entry, add="+")

    def _create_impreso_row(self, parent: ctk.CTkFrame, row: int) -> None:
        ctk.CTkLabel(parent, text="Impreso").grid(row=row, column=0, padx=8, pady=6, sticky="w")
        self.impreso_selector = ctk.CTkSegmentedButton(
            parent, values=["NO", "SI"], width=120,
            selected_color="#217346", selected_hover_color="#185C37",
        )
        self.impreso_selector.set("NO")
        self.impreso_selector.grid(row=row, column=1, padx=8, pady=6, sticky="w")

    def _create_photo_row(self, parent: ctk.CTkFrame, row: int) -> None:
        ctk.CTkLabel(parent, text="Foto").grid(row=row, column=0, padx=8, pady=6, sticky="nw")
        photo_frame = ctk.CTkFrame(parent, fg_color="transparent")
        photo_frame.grid(row=row, column=1, padx=8, pady=6, sticky="ew")
        self.photo_label = PreviewLabel(photo_frame, text="Sin foto", width=68, height=80,
                                        fg_color=("gray85", "gray25"), corner_radius=6)
        self.photo_label.grid(row=0, column=0, rowspan=2, padx=(0, 10), sticky="w")
        ctk.CTkButton(photo_frame, text="CARGAR FOTO", width=140,
                      command=self._on_load_photo).grid(row=0, column=1, pady=(0, 4), sticky="w")
        ctk.CTkButton(photo_frame, text="QUITAR FOTO", width=140, fg_color="gray50", hover_color="gray40",
                      command=self._on_remove_photo).grid(row=1, column=1, sticky="w")

    def _get_value(self, key: str) -> str:
        return self._value_entries[key].get()

    def _format_ncal_entry(self, _event=None) -> None:
        """Completa el Registro CAL con ceros a la izquierda hasta 6 digitos."""
        value = self._get_value("ncal")
        formatted = PersonalService.normalizar_ncal(value)
        if formatted != value:
            self._set_entry_value("ncal", formatted)
        self._update_print_availability()

    def _format_caducidad_entry(self, _event=None) -> None:
        """Muestra la fecha como DD/MM/AAAA si se puede interpretar; si no, la deja igual."""
        value = self._get_value("caducidad")
        try:
            formatted = PersonalService.formato_entrada(PersonalService.normalizar_caducidad(value))
        except ValueError:
            return
        if formatted and formatted != value:
            self._set_entry_value("caducidad", formatted)

    def _open_date_picker(self) -> None:
        picker = getattr(self, "_date_picker", None)
        if picker is not None and picker.winfo_exists():
            picker.focus_force()
            return
        try:
            iso = PersonalService.normalizar_caducidad(self._get_value("caducidad"))
            initial = date.fromisoformat(iso) if iso else None
        except ValueError:
            initial = None
        self._date_picker = DatePicker(self, self.date_button, initial, self._date_chosen)

    def _date_chosen(self, value: date) -> None:
        self._set_entry_value("caducidad", value.strftime("%d/%m/%Y"))
        self._update_print_availability()
        self._refresh_preview_if_shown()

    @staticmethod
    def _insert_uppercase(event) -> str | None:
        """Intercepta una minuscula y escribe directamente su mayuscula."""
        if not event.char or not event.char.isalpha() or event.char == event.char.upper():
            return None

        entry = event.widget
        try:
            if entry.selection_present():
                selection_start = entry.index("sel.first")
                selection_end = entry.index("sel.last")
                entry.delete(selection_start, selection_end)
                entry.icursor(selection_start)
        except Exception:
            # No hay una seleccion activa en el campo.
            pass

        cursor_position = entry.index("insert")
        entry.insert(cursor_position, event.char.upper())
        entry.icursor(cursor_position + len(event.char.upper()))
        return "break"

    @staticmethod
    def _force_uppercase(event) -> None:
        """Normaliza contenido pegado conservando la posicion del cursor."""
        entry = event.widget
        current_value = entry.get()
        uppercase_value = current_value.upper()
        if current_value == uppercase_value:
            return

        cursor_position = entry.index("insert")
        entry.delete(0, "end")
        entry.insert(0, uppercase_value)
        entry.icursor(cursor_position)

    def _on_load_photo(self) -> None:
        selected = filedialog.askopenfilename(
            title="Seleccionar foto del familiar",
            filetypes=[("Imagenes", "*.jpg *.jpeg *.png *.bmp *.webp"), ("Todos los archivos", "*.*")],
            parent=self,
        )
        if not selected:
            return
        try:
            self._set_photo(ImageService.preparar_foto(selected))
        except ValueError as exc:
            messagebox.showerror("Foto no valida", str(exc), parent=self)
            return
        self._refresh_preview_if_shown()

    def _on_remove_photo(self) -> None:
        self._set_photo(None)
        self._refresh_preview_if_shown()

    def _set_photo(self, photo: bytes | None) -> None:
        self._current_photo = photo
        if photo is None:
            self.photo_label.configure(image=None, text="Sin foto")
            self._photo_ctk_image = None
            return
        with Image.open(BytesIO(photo)) as source:
            thumbnail = ImageOps.fit(source.convert("RGB"), (68, 80), Image.Resampling.LANCZOS, centering=(0.5, 0.3))
        self._photo_ctk_image = ctk.CTkImage(light_image=thumbnail, dark_image=thumbnail, size=(68, 80))
        self.photo_label.configure(image=self._photo_ctk_image, text="")

    def _refresh_preview_if_shown(self) -> None:
        if self._last_carnet_image is not None:
            self._on_preview()

    def _export_personal(self) -> None:
        try:
            if self.personal_repository is None:
                raise ValueError("No se pudo acceder a la base de datos de familiares.")
            workers = self.personal_repository.listar()
            if not workers:
                messagebox.showinfo("Exportar data", "No hay familiares guardados para exportar.", parent=self)
                return
            output_path = filedialog.asksaveasfilename(
                title="Exportar familiares a Excel", defaultextension=".xlsx",
                initialfile="familiares.xlsx", filetypes=[("Excel", "*.xlsx")], parent=self,
            )
            if not output_path:
                return
            PersonalExportService.exportar(workers, output_path)
        except Exception as exc:
            messagebox.showerror("No se pudo exportar", str(exc), parent=self)
            return
        messagebox.showinfo("Datos exportados", f"Se exportaron {len(workers)} familiares a:\n{output_path}", parent=self)

    def _load_personal(self) -> None:
        selected = filedialog.askopenfilename(
            title="Seleccionar archivo de familiares",
            filetypes=[("Archivos de Excel", "*.xlsx")],
        )
        if not selected:
            return

        try:
            if self.personal_repository is None:
                self.personal_repository = PersonalRepository()
            workers = PersonalService.cargar(selected)
            inserted, duplicates = self.personal_repository.guardar(workers)
            self._refresh_personal()
            messagebox.showinfo(
                "Familiares cargados",
                f"Guardados en la base de datos: {inserted}.\n"
                f"Omitidos por Registro CAL duplicado: {duplicates}.",
            )
        except (ValueError, FileNotFoundError) as exc:
            messagebox.showerror("No se pudieron cargar los familiares", str(exc))
        except Exception as exc:  # pragma: no cover - seguridad ante archivos invalidos
            messagebox.showerror(
                "No se pudieron cargar los familiares",
                f"Error al importar el Excel o acceder a la base de datos.\nDetalle: {exc}",
            )

    def _search_personal(self, query: str) -> list[str]:
        if self.personal_repository is None:
            return []
        try:
            matches = self._build_worker_labels(self.personal_repository.listar(query))
        except Exception as exc:
            messagebox.showerror("No se pudo buscar", str(exc), parent=self)
            return []
        self._personal_by_label.update(matches)
        return list(matches)

    def _refresh_personal(self) -> None:
        workers = self.personal_repository.listar()
        self._personal_by_label = self._build_worker_labels(workers)
        labels = list(self._personal_by_label)
        self.personal_selector.configure(
            values=labels or ["Sin familiares guardados"],
            state="readonly" if labels else "disabled",
        )
        self.personal_selector.set("")
        for label, worker in self._personal_by_label.items():
            if worker.ncal == self._selected_ncal:
                self.personal_selector.set(label)
                break

    def _select_worker(self, selected_label: str) -> None:
        worker = self._personal_by_label.get(selected_label)
        if worker is None:
            return

        self._selected_ncal = worker.ncal
        for key, _ in FIELDS:
            value = getattr(worker, key)
            if key == "caducidad":
                value = PersonalService.formato_entrada(value)
            self._set_entry_value(key, value)
        self.impreso_selector.set(worker.impreso_texto)
        try:
            photo = self.personal_repository.obtener_foto(worker.ncal) if self.personal_repository else None
        except Exception:
            photo = None
        self._set_photo(photo)
        self._last_carnet_image = None
        self._on_preview()
        self._update_print_availability()

    def _set_entry_value(self, key: str, value: str) -> None:
        entry = self._value_entries[key]
        if isinstance(entry, ctk.CTkComboBox):
            entry.set(value)
            return
        entry.delete(0, "end")
        entry.insert(0, value)

    def _clear_form(self) -> None:
        for key, _ in FIELDS:
            self._set_entry_value(key, "")
        self.impreso_selector.set("NO")
        self._set_photo(None)

    @staticmethod
    def _build_worker_labels(workers: list[PersonalData]) -> dict[str, PersonalData]:
        labels: dict[str, PersonalData] = {}
        for worker in workers:
            label = (f"{worker.nombre_completo} - {worker.parentesco} de {worker.titular_completo}"
                     f" (Reg. {worker.ncal}) - Impreso: {worker.impreso_texto}")
            labels[label] = worker
        return labels

    def _on_preview(self) -> None:
        """Dibuja lo que haya en el formulario, aunque falten datos (o este vacio)."""
        try:
            data = self._collect_preview_data()
            carnet = self._build_carnet(data, validar=False)
            self._last_carnet_image = carnet
            self._update_preview(carnet)
        except ValueError as exc:
            messagebox.showwarning("Datos invalidos", str(exc))
        except FileNotFoundError as exc:
            messagebox.showerror("Archivo no encontrado", str(exc))
        except OSError as exc:
            messagebox.showerror("Error de archivo", f"Ocurrio un error de archivo: {exc}")
        except Exception as exc:  # pragma: no cover - seguridad ante errores inesperados
            messagebox.showerror("Error inesperado", f"No se pudo generar la vista previa: {exc}")

    def _find_selected(self) -> PersonalData | None:
        return next((worker for worker in self._personal_by_label.values()
                     if worker.ncal == self._selected_ncal), None)

    def _on_delete(self) -> None:
        ncal = self._selected_ncal
        if ncal is None or self.personal_repository is None:
            messagebox.showwarning("Selecciona un familiar", "Selecciona el familiar que quieres eliminar.", parent=self)
            return
        worker = self._find_selected()
        name = worker.nombre_completo if worker is not None else "Familiar seleccionado"
        if not messagebox.askyesno(
            "Eliminar familiar",
            f"¿Estás seguro que quieres eliminarlo?\n\n{name} (Reg. {ncal})",
            icon="warning", default="no", parent=self,
        ):
            return
        try:
            self.personal_repository.eliminar(ncal)
        except Exception as exc:
            messagebox.showerror("No se pudo eliminar", str(exc), parent=self)
            return

        self._selected_ncal = None
        self._clear_form()
        self._last_carnet_image = None
        self.preview_label.configure(image=None, text="Sin vista previa")
        self._preview_ctk_image = None
        self._update_print_availability()
        try:
            self._refresh_personal()
        except Exception as exc:
            self._personal_by_label = {}
            self.personal_selector.configure(values=["Lista no disponible"], state="disabled")
            self.personal_selector.set("Lista no disponible")
            messagebox.showwarning("Familiar eliminado", f"Se elimino el familiar, pero no se pudo actualizar la lista: {exc}", parent=self)
            return
        messagebox.showinfo("Familiar eliminado", f"Se elimino a {name}.", parent=self)

    def _on_save(self) -> None:
        if self._selected_ncal is not None:
            original = self._find_selected()
            name = original.nombre_completo if original is not None else "Familiar seleccionado"
            if not messagebox.askyesno(
                "Modificar familiar",
                f"¿Estás seguro de que quieres modificarlo?\n\n{name} (Reg. {self._selected_ncal})",
                icon="warning", default="no", parent=self,
            ):
                return
        try:
            worker = self._collect_carnet_data()
            if self.personal_repository is None:
                self.personal_repository = PersonalRepository()
            self.personal_repository.guardar_persona(worker, self._selected_ncal)
        except ValueError as exc:
            messagebox.showwarning("Datos invalidos", str(exc))
            return
        except Exception as exc:
            messagebox.showerror("No se pudo guardar", f"No se pudieron guardar los datos: {exc}")
            return

        self._selected_ncal = worker.ncal
        self._last_carnet_image = None
        self._update_print_availability()
        try:
            self._refresh_personal()
        except Exception as exc:
            messagebox.showwarning("Datos guardados", f"Se guardaron los datos, pero no se pudo actualizar la lista: {exc}")
            return
        messagebox.showinfo("Datos guardados", f"Se guardaron los datos de {worker.nombre_completo} (Reg. {worker.ncal}).")

    def _raw_form(self) -> dict:
        raw = {key: self._value_entries[key].get() for key, _ in FIELDS}
        raw["impreso"] = self.impreso_selector.get()
        return raw

    def _missing_fields(self) -> list[str]:
        return PersonalService.faltantes(self._raw_form())

    def _can_print_current(self) -> bool:
        return not self._missing_fields()

    @staticmethod
    def _missing_message(missing: list[str]) -> str:
        return "Faltan estos datos:\n\n" + "\n".join(f"  •  {item}" for item in missing)

    def _update_print_availability(self, _event=None) -> None:
        """IMPRIMIR siempre se puede pulsar; aqui solo se muestra lo que falta."""
        if self._print_pending:
            return
        self.print_button.configure(state="normal")
        missing = self._missing_fields()
        current = self.print_status.cget("text")
        if missing:
            self.print_status.configure(text="Para imprimir falta: " + ", ".join(missing) + ".",
                                        text_color=("gray30", "gray70"))
        elif current.startswith("Para imprimir falta"):
            self.print_status.configure(text="")

    def _on_print_pdf(self) -> None:
        if self._print_pending:
            return
        missing = self._missing_fields()
        if missing:
            self._update_print_availability()
            messagebox.showwarning("Faltan datos para imprimir", self._missing_message(missing), parent=self)
            return
        try:
            data = self._collect_carnet_data()
            self._last_carnet_image = self._build_carnet(data)
            self._update_preview(self._last_carnet_image)
            temporary_path = Path(tempfile.gettempdir()) / f"carnet-zebra-{uuid4().hex}.pdf"
            PdfService.generate_pdf(
                front_image=self._last_carnet_image,
                back_image=self._get_back_image(),
                output_folder=temporary_path.parent,
                filename=temporary_path.name,
            )
        except Exception as exc:
            self.print_status.configure(text=f"No se pudo preparar el carnet: {exc}", text_color="#DC2626")
            return

        self._print_pending = True
        self.print_button.configure(state="disabled")
        self.print_status.configure(text="Generando trabajo y enviando a la Zebra...", text_color=("gray30", "gray70"))

        def send():
            try:
                job_id = ZebraPrinterService().print_pdf(temporary_path)
                message = f"Trabajo {job_id} enviado a Zebra." if job_id is not None else "Trabajo enviado a Zebra."
                self._print_results.put((True, message, data.ncal))
            except Exception as exc:
                self._print_results.put((False, str(exc), data.ncal))
            finally:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass

        Thread(target=send, daemon=False).start()
        self.after(150, self._check_print_result)

    def _check_print_result(self) -> None:
        try:
            success, message, ncal = self._print_results.get_nowait()
        except Empty:
            self.after(150, self._check_print_result)
            return
        self._print_pending = False
        self._update_print_availability()
        if success:
            message += " " + self._mark_printed(ncal)
        self.print_status.configure(text=message, text_color=("#217346" if success else "#DC2626"))

    def _mark_printed(self, ncal: str) -> str:
        """Tras imprimir: Impreso = SI en el formulario y, si esta guardado, en la base de datos."""
        if PersonalService.normalizar_ncal(self._value_entries["ncal"].get()) == ncal:
            self.impreso_selector.set("SI")
        if self.personal_repository is None or self._selected_ncal != ncal:
            return "Guarda al familiar para registrar Impreso = SI."
        try:
            self.personal_repository.marcar_impreso(ncal)
            self._refresh_personal()
        except Exception as exc:
            return f"No se pudo marcar como impreso: {exc}"
        return "Marcado como impreso."

    def _on_generate_pdf(self) -> None:
        missing = self._missing_fields()
        if missing:
            messagebox.showwarning("Faltan datos para generar el PDF", self._missing_message(missing), parent=self)
            return
        try:
            data = self._collect_carnet_data()
            self._last_carnet_image = self._build_carnet(data)
            self._update_preview(self._last_carnet_image)

            default_name = f"REG_{data.ncal}_{data.apellidos}_{data.nombres}.pdf".replace(" ", "_")
            output_path = filedialog.asksaveasfilename(
                title="Guardar PDF",
                defaultextension=".pdf",
                initialfile=default_name,
                filetypes=[("PDF", "*.pdf")],
            )
            if not output_path:
                return

            PdfService.generate_pdf(
                front_image=self._last_carnet_image,
                back_image=self._get_back_image(),
                output_folder=Path(output_path).parent,
                filename=Path(output_path).name,
            )

            messagebox.showinfo("PDF generado", f"PDF guardado en:\n{output_path}")
        except ValueError as exc:
            messagebox.showwarning("Datos invalidos", str(exc))
        except FileNotFoundError as exc:
            messagebox.showerror("Archivo no encontrado", str(exc))
        except Exception as exc:  # pragma: no cover - seguridad ante errores inesperados
            messagebox.showerror("Error inesperado", f"No se pudo generar el PDF: {exc}")

    def _collect_carnet_data(self) -> PersonalData:
        """Lee el formulario, lo normaliza y valida. Lanza ValueError si falta algo."""
        self._format_ncal_entry()
        raw = self._raw_form()
        missing = PersonalService.faltantes(raw)
        if missing:
            raise ValueError(self._missing_message(missing))
        return PersonalService.normalizar(raw, foto=self._current_photo)

    def _collect_preview_data(self) -> PersonalData:
        """Como _collect_carnet_data, pero sin exigir nada (para la vista previa)."""
        return PersonalService.normalizar(self._raw_form(), foto=self._current_photo, validar=False)

    def _build_carnet(self, data: PersonalData, validar: bool = True) -> Image.Image:
        return self.carnet_service.generar_carnet(data, validar)

    def _get_back_image(self) -> Image.Image:
        if self._back_image is None:
            self._back_image = self.carnet_service.generar_reverso()
        return self._back_image

    def _show_back_preview(self) -> None:
        try:
            self._back_ctk_image = self._to_preview(self._get_back_image())
        except Exception:
            return
        self.back_preview_label.configure(image=self._back_ctk_image, text="")

    @staticmethod
    def _to_preview(image: Image.Image) -> ctk.CTkImage:
        preview_image = image.copy()
        preview_image.thumbnail(PREVIEW_SIZE, Image.Resampling.LANCZOS)
        return ctk.CTkImage(light_image=preview_image, dark_image=preview_image, size=preview_image.size)

    def _update_preview(self, image: Image.Image) -> None:
        self._preview_ctk_image = self._to_preview(image)
        self.preview_label.configure(image=self._preview_ctk_image, text="")
