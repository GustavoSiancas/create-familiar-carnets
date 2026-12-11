# create-familiar-carnets

Carnet Familiar del CAL (horizontal, CR80). Se genera sobre dos plantillas:

- `assets/front.jpg`: frente. Se completa con la foto del familiar (recuadro blanco),
  el titular (linea 1 apellidos, linea 2 nombres), Registro CAL, Caducidad, el nombre
  del familiar en azul (linea 1 apellidos, linea 2 nombres) y el Parentesco sobre la banda azul.
- `assets/back.jpg`: reverso fijo.
- `assets/example.jpg`: referencia de como debe quedar el frente. Las posiciones,
  tamanos y colores estan en `models/constants.py` (`TEXT_STYLES`, `PHOTO_BOX`).

Las plantillas miden 502 x 325 px; se amplian x2 antes de escribir (1004 x 650 px,
~300 dpi) para que el texto salga nitido. Cada linea se achica si no entra hasta el
margen derecho; si aun al tamano minimo es muy larga, se comprime en horizontal.
La caducidad se imprime como `22 OCT. 2028` (meses: ENE FEB MAR ABR MAY JUN JUL AGO SET OCT NOV DIC).
El Registro CAL solo admite numeros y se completa con ceros hasta 6 digitos (4567 -> 004567).

Fuentes (Montserrat, licencia OFL) en `assets/fonts`: SemiBold (titular), Bold
(registro, caducidad y parentesco) y ExtraBold (nombre del familiar), con tamano y
espaciado entre letras ajustados contra el example.

CADUCIDAD se puede escribir (DD/MM/AAAA) o elegir con el boton "Elegir fecha", que abre
un calendario con mes y ano desplegables y atajos +1, +2, +3 y +5 anos desde hoy.

## Datos

Campos obligatorios para imprimir o generar el PDF: Registro CAL, Apellidos, Nombres,
Titular Apellidos, Titular Nombres, Parentesco y Caducidad. Si falta alguno, IMPRIMIR y
GENERAR PDF muestran la lista de lo que falta (tambien se ve debajo de IMPRIMIR).
La vista previa no exige nada: dibuja lo que haya, incluso con el formulario vacio.

Impreso (SI/NO): NO por defecto y editable. Al enviar el carnet a la Zebra sin error
pasa a SI; si el familiar esta guardado, se registra en la base de datos al instante,
y si no, se guarda al pulsar GUARDAR. La foto es opcional: sin foto el recuadro
queda en blanco. CARGAR FOTO acepta JPG, PNG, BMP o WEBP; se corrige la orientacion,
se recorta al recuadro sin deformarla y se guarda en la base de datos.

El boton CARGAR AL SISTEMA importa archivos .xlsx a SQLite. Encabezados del Excel
(en cualquier orden; se ignoran otras columnas):

| Columna            | Alias aceptados                                         |
|--------------------|---------------------------------------------------------|
| Registro CAL       | Registro, NCAL, N° CAL, Nro CAL, CAL                     |
| Apellidos          | Apellido, Apellidos Familiar                            |
| Nombres            | Nombre, Nombres Familiar                                |
| Titular Apellidos  | Apellidos Titular                                       |
| Titular Nombres    | Nombres Titular                                         |
| Parentesco         |                                                         |
| Caducidad          | Fecha Caducidad, Fecha de Caducidad, Vencimiento        |
| Impreso (opcional) | Impresion. Valores SI/NO; vacio o sin columna = NO       |

La caducidad puede ser una celda de fecha o texto DD/MM/AAAA. El Excel no trae fotos:
se agregan despues desde la aplicacion. EXPORTAR DATA genera un Excel con los mismos
encabezados, listo para volver a importar.

Base de datos: data/familiares.sqlite3 en desarrollo y
%LOCALAPPDATA%/CarnetFamiliares/familiares.sqlite3 en la aplicacion compilada.
La tabla Familiares tiene NCAL (Registro CAL, UNIQUE), Apellidos, Nombres,
TitularApellidos, TitularNombres, Parentesco, Caducidad (AAAA-MM-DD), Impreso (0/1)
y Foto (JPEG). Una base creada antes de existir Impreso recibe la columna al abrirse, con NO.
La carga omite los Registro CAL existentes sin modificarlos e informa las cantidades
guardadas y omitidas. La importacion usa una transaccion: un error revierte toda la carga.

El boton amarillo GUARDAR persiste todos los datos y la foto. Actualiza al familiar
seleccionado, incluso si cambia su Registro CAL. Sin seleccion, crea uno nuevo.
Los Registro CAL duplicados se rechazan. El buscador encuentra por nombre del
familiar, nombre del titular o Registro CAL.

Ejecutar: python app.py
Pruebas: python -m unittest discover -s tests

## Compilacion de Windows (PowerShell, desde la raiz del proyecto)

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed `
    --name Generacion_Carnet_Familiar --icon assets\app.ico `
    --add-data "assets;assets" --collect-data customtkinter `
    --additional-hooks-dir install\hooks `
    --exclude-module numpy --exclude-module onnxruntime --exclude-module pymupdf.layout `
    --exclude-module pymupdf_layout --exclude-module pymupdf4llm app.py
& 'C:\Program Files\Inno Setup 7\ISCC.exe' install\s.iss
```
Ejecutable: dist/Generacion_Carnet_Familiar.exe.
Instalador: install/Output/Generacion_Carnet_Familiar_Setup.exe.
`install/hooks/hook-pymupdf.py` y los `--exclude-module` evitan empaquetar modelos de IA y
numpy que pueden venir en el entorno con pymupdf-layout/pymupdf4llm (el .exe pasa de ~99 MB a ~45 MB).
El instalador tiene su propio AppId: no reemplaza a las apps de defensores ni de trabajadores.
La base de datos no se incluye en el instalador ni se elimina al desinstalar.

## PDF

Dos paginas horizontales de 85.60 mm de ancho por 53.98 mm de alto: el frente y el
reverso a pagina completa, sin hoja A4 ni margenes agregados. Imprimir en tamano
real / 100 %. La impresion directa en la Zebra se describe en docs/zebra-printing.md.
