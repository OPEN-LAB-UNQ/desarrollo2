# Desarrollo2

**Desarrollo2** es una herramienta modular de innovación educativa desarrollada por **OPEN LAB**, proyecto de extensión de la **Universidad Nacional de Quilmes** (Argentina). Se basa en el modelo **EDID** (Evaluación Dialógica con IA e Intervención Docente), formulado por Maximiliano Pérez y Ana Belén Gómez Reyes:

> Pérez, M. y Gómez Reyes, A. B. (2025). «Más allá del algoritmo: el sentido pedagógico de la evaluación en tiempos de IA». *Divulgatio*, 10(28), 40–65. https://doi.org/10.48160/25913530di28.557

> **Instalá siempre la [última versión](https://github.com/OPEN-LAB-UNQ/desarrollo2/releases/latest).** Las anteriores quedan solo como historial y no deben instalarse.

## Qué hace

El estudiante trabaja sobre un caso y conversa con una IA orientada a preguntar y pedir fundamentos, no a resolver. El docente define cómo acompaña la IA, ve el recorrido de cada estudiante, interviene cuando hace falta y evalúa el proceso además de la entrega.

**Núcleo** (siempre activo):

- el estudiante conduce la conversación y la IA está orientada a hacerlo pensar;
- el docente ve el diálogo y puede intervenir;
- el recorrido queda registrado;
- **la nota la pone siempre el docente**: la IA no la asigna. 

**Módulos optativos**, que cada docente activa según su actividad: punto de partida sin IA, hitos del diálogo, declaración de autoría, reflexión metacognitiva, coevaluación entre pares, debate grupal, bibliografía de la actividad, actores del caso representados por la IA, «docente como IA» y Rebuild (reconstrucción del razonamiento, con una IA nueva que no conoce el recorrido anterior o sin asistencia). Los módulos «docente como IA» y Rebuild fueron ideados por Maximiliano Pérez.

**Funciones que decide quien instala** (una variable de entorno fija cómo vienen y la administración puede encenderlas o apagarlas): de fábrica, nada asiste la evaluación. El análisis de la entrega, el análisis por estudiante con IA (evidencias por criterio, borrador de devolución y juicio docente asistido) y la voz (dictado y lectura) vienen **apagados**. También vienen apagadas las dos ayudas de diseño para el docente, que no usan datos de estudiantes: una propone la consigna y las preguntas guía, y la otra los criterios con sus niveles.

**Transparencia:** cuando la corrección se apoyó en la IA, el estudiante lo lee junto a la devolución. Además, la aplicación arma un borrador de autoevaluación de riesgo para presentar ante un comité de ética.

No reemplaza al aula virtual: se usa junto con ella e incluye integración **LTI 1.3** con Moodle (ingreso y devolución de la nota al libro de calificaciones).

- Presentación pública: https://desarrollo2.com/latam/presentacion
- Demostración sin cuenta, con un caso ficticio: https://desarrollo2.com/latam/demo

## Documentación

| Documento | Para qué |
| --- | --- |
| [Guía de usuario](docs/GUIA_DE_USO.md) | Recorrido del docente y del estudiante, con capturas |
| [Información para instituciones](docs/PARA_INSTITUCIONES.md) | Datos que se guardan, riesgo, usos previstos y responsabilidades |
| [Guía de instalación](docs/INSTALACION.md) | Servidor, PostgreSQL, variables de entorno, correo, primer docente y LTI 1.3 con Moodle |
| [Cómo contribuir](CONTRIBUTING.md) | Informar fallas y proponer cambios |
| [Código de conducta](CODE_OF_CONDUCT.md) | Pautas de participación |
| [Seguridad](SECURITY.md) | Cómo reportar una vulnerabilidad en privado |
| [`ops/`](ops/) | Unidades de systemd y procedimientos de privacidad, respaldo e incidentes que usa OPEN LAB, para adaptar |

## Estado y alcance

Desarrollo2 está en proceso, en etapa de pilotaje. La instancia que opera OPEN LAB se usa hoy en experiencias universitarias de Argentina y Colombia; por ahora no opera en la Unión Europea, el resto de Europa ni Estados Unidos.

Este repositorio publica el código, no un servicio: quien instale Desarrollo2 en otra institución o en otro país es responsable de su instancia y de cumplir la normativa de protección de datos y de inteligencia artificial que corresponda.

## Inclusión, acceso e interoperabilidad

- **Género:** la IA tiene la indicación de no suponer el género de quien escribe y de no reforzar estereotipos.
- **Accesibilidad:** se corrigieron problemas de contraste, de campos y de avisos para lectores de pantalla en la vista de estudiantes. Falta probarla con lectores de pantalla y con personas usuarias.
- **Trabajo sin conexión (opcional, apagado por defecto):** cada institución puede activarlo: la actividad se descarga, se escribe sin internet y el docente importa el trabajo. En este modo no hay IA ni seguimiento en vivo.
- **Aula virtual:** integración con Moodle mediante LTI 1.3.

## Requisitos

- Linux y **Python 3.11** (versión probada)
- PostgreSQL 13 o posterior (SQLite solo para pruebas locales)
- Redis para los límites de uso (opcional en desarrollo)
- Un servicio de correo SMTP con STARTTLS, para los enlaces de acceso
- Una clave de un proveedor de IA compatible con la API de OpenAI, o un servidor de IA con esa misma API

## Instalación rápida

```bash
git clone https://github.com/OPEN-LAB-UNQ/desarrollo2.git
cd desarrollo2
python3.11 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # completar las variables obligatorias
python scripts/alta_docente.py docente@su-institucion.edu --confirm
python scripts/crear_actividad.py docente@su-institucion.edu --titulo "Mi primera actividad" --confirm
gunicorn -c gunicorn.conf.py --worker-class gthread --threads 100 --workers 1 --bind 127.0.0.1:5102 app:app
```

Las tablas se crean solas en una base vacía. Para ingresar desde el navegador hacen falta HTTPS y el correo configurado: el detalle está en la [guía de instalación](docs/INSTALACION.md).

## Pruebas

```bash
python -m unittest discover -p "test_*.py"
```

Correr las pruebas en una copia sin archivo `.env`, para que no usen la configuración ni la base de una instalación en uso.

## Privacidad

La aplicación minimiza los datos que envía a la IA: retira correos e identificadores y usa seudónimos. Las conversaciones se depuran a los doce meses del cierre de la cursada. Antes de usarla con estudiantes, cada institución debe adaptar el aviso de privacidad (`templates/privacidad.html`) a su normativa y designar a su responsable del tratamiento.

## Autores y mantenimiento

El código lo desarrolla el equipo de **OPEN LAB** (Universidad Nacional de Quilmes):

- **Maximiliano Pérez**, director de OPEN LAB, responsable del proyecto y de su mantenimiento (del código, no de los datos de ninguna instalación).
- **Sebastián Torre**, codirector de OPEN LAB.
- **Ana Belén Gómez Reyes**, coordinación académica.

El modelo pedagógico EDID es de Maximiliano Pérez y Ana Belén Gómez Reyes (cita arriba).

**Contacto de mantenimiento:** <maximiliano.perez@unq.edu.ar>. Las fallas de seguridad se informan en privado, según [SECURITY.md](SECURITY.md).

## Qué no incluye este repositorio

- Datos de estudiantes ni de cuentas, claves o configuraciones de producción.
- El logo de la UNQ y otras imágenes institucionales: en su lugar hay una imagen genérica para reemplazar.
- Los materiales didácticos y la serie «Pensar con la máquina sin dejar de pensar», de Maximiliano Pérez, que se publican aparte con licencia CC BY 4.0.

## Licencia

Código publicado con licencia [MIT](LICENSE). Las bibliotecas de terceros incluidas en `static/vendor/` conservan sus propias licencias.

La licencia MIT se refiere al código. No autoriza a usar los nombres ni los logos de la Universidad Nacional de Quilmes, de OPEN LAB o de sus autores para promocionar, avalar o identificar otra instalación o producto. Las copias deben conservar el aviso de autoría, sin que eso implique respaldo.

Quien descarga, instala o usa este programa por su cuenta, sea una persona o una institución, es responsable de su instalación, de los datos personales que trate y de cumplir las normas de su país. Ni los autores, ni OPEN LAB, ni la Universidad Nacional de Quilmes operan esas instalaciones, acceden a sus datos ni responden por ellas, salvo acuerdo expreso por escrito.

## Alcance territorial

Este proyecto no se ofrece como servicio ni se comercializa en la Unión Europea, el resto de Europa ni Estados Unidos. Quien instale o use una copia es responsable de cumplir las leyes del lugar donde lo haga.
