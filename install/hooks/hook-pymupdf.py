# Reemplaza el hook estandar de pymupdf (pyinstaller-hooks-contrib), que copia todos
# los datos del paquete. Si el entorno tiene pymupdf-layout / pymupdf4llm, eso incluye
# modelos ONNX y librerias de desarrollo (~40 MB) que esta app no usa: solo se excluyen.
from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files("pymupdf", excludes=["layout", "layout/**", "mupdf-devel", "mupdf-devel/**"])
