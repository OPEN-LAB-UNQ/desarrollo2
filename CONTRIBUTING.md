# Cómo contribuir

Gracias por tu interés en Desarrollo2. Estas pautas buscan que cada cambio mantenga lo que la herramienta promete: el estudiante conduce su trabajo, el docente ve el recorrido y decide, y la IA acompaña sin calificar.

## Informar un fallo

Abrí un *issue* con:

- qué hiciste, qué esperabas y qué pasó;
- el commit o la versión que estás usando y la base de datos (PostgreSQL o SQLite);
- si es posible, los pasos para reproducirlo con **datos ficticios**. Nunca subas datos de estudiantes, correos reales, claves ni capturas de una instalación en uso.

**Las vulnerabilidades no se informan en un issue.** Seguí el procedimiento privado de [SECURITY.md](SECURITY.md).

## Proponer un cambio

1. Hacé un *fork* y una rama con un nombre descriptivo.
2. Instalá las dependencias en un entorno virtual con Python 3.11: `pip install -r requirements.txt`.
3. Agregá una prueba que reproduzca el problema o que describa el comportamiento nuevo.
4. Corré la suite en una copia **sin archivo `.env`**:

   ```bash
   python -m unittest discover -p "test_*.py"
   ```

   Las pruebas de PostgreSQL se saltean si no hay una base temporal configurada.
5. Si cambiás pantallas, probalas en el navegador como docente y como estudiante, y revisá que la consola no muestre errores de la política de seguridad de contenido.
6. Abrí un *pull request* explicando qué cambia, por qué y cómo lo verificaste.

## Reglas que no se negocian

- **La IA no califica**: no asigna ni modifica notas, ni ordena o puntúa estudiantes.
- No se infieren emociones ni estados de ánimo.
- No se amplía lo que se envía al proveedor de IA sin revisar la minimización de datos (`ops/MINIMIZACION_IA.md`).
- Toda ruta nueva verifica la sesión, el rol y el permiso sobre la actividad.
- Si cambiás `templates/privacidad.html`, subí la versión del aviso en `privacy.py`.
- No se quitan ni se aflojan pruebas para que la suite pase.
- Las bibliotecas incluidas en `static/vendor/` se actualizan junto con su licencia y su huella en `static/vendor/manifest.json`.

## Estilo

- Nombres, comentarios y mensajes al usuario en español, en lenguaje llano.
- Cambios pequeños y fáciles de revisar.

## Conducta

La participación en el proyecto se rige por el [código de conducta](CODE_OF_CONDUCT.md).
