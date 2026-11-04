# Desarrollo2

**Desarrollo2** es una herramienta modular de innovación educativa desarrollada por **OPEN LAB**, proyecto de extensión de la **Universidad Nacional de Quilmes** (Argentina). Se basa en el modelo **EDID** (Evaluación Dialógica con IA e Intervención Docente), formulado por Maximiliano Pérez y Ana Belén Gómez Reyes:

> Pérez, M. y Gómez Reyes, A. B. (2025). «Más allá del algoritmo: el sentido pedagógico de la evaluación en tiempos de IA». *Divulgatio*, 10(28), 40–65. https://doi.org/10.48160/25913530di28.557

## Qué hace

El estudiante trabaja sobre un caso y conversa con una IA orientada a preguntar y pedir fundamentos, no a resolver. El docente define cómo acompaña la IA, ve el recorrido de cada estudiante, interviene cuando hace falta y evalúa el proceso además de la entrega.

**Núcleo** (siempre activo):

- el estudiante conduce la conversación y la IA está orientada a hacerlo pensar;
- el docente ve el diálogo y puede intervenir;
- el recorrido queda registrado;
- **la nota la pone siempre el docente**: la IA señala evidencias por criterio, pero no califica.

**Módulos optativos**, que cada docente activa según su actividad: punto de partida sin IA, declaración de autoría, reflexión metacognitiva, coevaluación entre pares, debate grupal, bibliografía de la actividad, actores del caso representados por la IA, juicio docente asistido, «docente como IA» y Rebuild (reconstrucción del razonamiento). Los módulos «docente como IA» y Rebuild fueron ideados por Maximiliano Pérez.

No reemplaza al aula virtual: se usa junto con ella e incluye integración **LTI 1.3** con Moodle (ingreso y devolución de la nota al libro de calificaciones).

Presentación pública: https://desarrollo2.entornodepruebas.com.ar/presentacion

## Estado y alcance

Desarrollo2 está en proceso, en etapa de pilotaje. La instancia que opera OPEN LAB se usa hoy en experiencias universitarias de Argentina y Colombia; por ahora no opera en la Unión Europea ni en Estados Unidos, y su adaptación a la normativa europea está en preparación.

Este repositorio publica el código, no un servicio: quien instale Desarrollo2 en otra institución o en otro país es responsable de su instancia y de cumplir la normativa de protección de datos y de inteligencia artificial que corresponda.

## Requisitos

- Python 3.9 o superior
- PostgreSQL (o SQLite para pruebas locales)
- Redis (límites de uso; opcional en desarrollo)
- Una clave de un proveedor de IA compatible con la API de OpenAI, o un servidor de IA local con esa misma API

## Instalación

```bash
git clone https://github.com/OPEN-LAB-UNQ/desarrollo2.git
cd desarrollo2
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # completar las variables
gunicorn -c gunicorn.conf.py app:app
```

En `ops/` hay una unidad de systemd de referencia y los procedimientos de privacidad, respaldo y gestión de incidentes que usa OPEN LAB, pensados para que otra institución pueda adaptarlos.

## Pruebas

```bash
python -m unittest discover -p "test_*.py"
```

## Privacidad

La aplicación minimiza los datos que envía a la IA: retira correos e identificadores y usa seudónimos. Las conversaciones se depuran a los doce meses del cierre de la cursada. Antes de usarla con estudiantes, cada institución debe adaptar el aviso de privacidad (`templates/privacidad.html`) a su normativa y designar a su responsable del tratamiento.

## Qué no incluye este repositorio

- Datos de estudiantes ni de cuentas, claves o configuraciones de producción.
- El logo de la UNQ y otras imágenes institucionales: cada institución usa las suyas.
- Los materiales didácticos y la serie «Pensar con la máquina sin dejar de pensar», de Maximiliano Pérez, que se publican aparte con licencia CC BY 4.0.

## Licencia

Código publicado con licencia [MIT](LICENSE). Las bibliotecas de terceros incluidas en `static/vendor/` conservan sus propias licencias.
