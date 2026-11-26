# Fase 0 — Inventario y plan: permisos entre docentes y actividades

Fecha: 07/10/2026 · Rama `permisos-docentes` · Solo lectura: no se modificó código de la aplicación.
Base: `app.py`, `db.py`, `rebuild.py`, `teacher_pending.py`, `research_draft.py`, `account_auth.py`.

## 1. Rutas HTTP y eventos Socket.IO que exigen rol docente

Permiso propuesto: **ver** (consultar datos de la actividad), **editar** (modificar datos de la
actividad o de sus estudiantes), **administrar** (borrar, activar globalmente, gestionar docentes).
"Contexto" indica de dónde sale la actividad sobre la que opera la ruta:
`?session_id` = parámetro de la petición, con reserva al contexto propio del alumno o al global;
`global` = configuración `sesion_activa_id` / `caso_activo_id`; `sugerencia` = de la fila guardada.

### Panel y configuración (app.py)

| Línea | Ruta | Contexto | Expone / modifica | Permiso |
|---|---|---|---|---|
| 962 | GET/POST `/docente` | global | Panel; casos, sesiones, prompt marco (POST) | ver; el POST de prompts, administrar |
| 992 | GET `/docente/guia` | — | Guía estática | cualquier docente |
| 1696 | GET `/api/docente/trabajos_contactos` | todas | Lista de todas las actividades con contactos | ver, **filtrar en la consulta** |
| 1734 | POST `/api/docente/trabajos_contactos/activar` | escribe global | Cambia `sesion_activa_id`/`caso_activo_id` | administrar (ver §3) |
| 1763 | GET `/api/docente/sesiones` | todas | Lista de sesiones | ver, filtrar |
| 1793 | GET/POST `/api/docente/codigo_acceso` | ?session_id | Código de acceso de la actividad; POST lo genera | ver / editar |
| 1818 | GET `/api/docente/metricas_edid` | ?session_id | Métricas de la actividad | ver |
| 1829 | POST `/api/docente/mecanismo_edid` | body session_id | Configuración pedagógica de la actividad | editar |
| 1886 | GET `/api/docente/diversidad` | ?session_id | Análisis de diversidad (IA) | ver |
| 1901 | GET `/docente/exportar_investigacion.csv` | ?session_id | Bloqueada (409) | administrar cuando se habilite |
| 2496 | POST `/docente/modo_caso` | escribe global | `modo_caso_activo` | administrar |
| 2502 | POST `/docente/casos/guardar` | caso | Crea/edita un caso (compartido) | editar; ver §4 riesgos |
| 2521 | POST `/docente/casos/activar` | escribe global | `caso_activo_id` **y cambia el caso de la sesión activa** | administrar |
| 2527 | POST `/docente/casos/duplicar` | caso | Duplica un caso | cualquier docente |
| 2535 | POST `/docente/casos/archivar` | caso | Archiva un caso | editar; ver §4 |
| 2541 | POST `/docente/sesiones/crear` | form | Crea actividad | cualquier docente; queda responsable |
| 2557 | POST `/docente/sesiones/activar` | escribe global | `activar_sesion` | administrar |
| 2575 | POST `/docente/borrar` | **global** | **Vacía toda la actividad activa global** (mensajes, entregas, evaluaciones, evidencias) | administrar; debe pasar a `session_id` explícito |
| 2629 | POST `/docente/borrar_alumno` | **global** | Borra a un alumno de la actividad activa global | administrar; ídem |

### Estudiantes de una actividad (app.py)

| Línea | Ruta | Contexto | Expone / modifica | Permiso |
|---|---|---|---|---|
| 1589 | GET `/api/docente/alumno_contextos/<alumno>` | alumno | Actividades del alumno | ver (solo las propias) |
| 1595 | GET `/api/docente/entrega/<alumno>` | ?session_id | Entrega final | ver |
| 1602 | GET `/api/docente/alumnos` | **global** | Lista de alumnos con estadísticas y visibilidad | ver; pasar a `session_id` explícito |
| 1854 | GET `/api/docente/evidencias/<alumno>` | ?session_id | Producción inicial, reflexión, transferencia | ver |
| 1864 | GET/POST `/api/docente/validacion/<alumno>` | ?session_id | Validación docente | ver / editar |
| 1958 | GET `/api/docente/historial/<alumno>` | ?session_id | Conversación completa con la IA y el docente | ver |
| 1966 | GET `/api/docente/analizar/<alumno>` | ?session_id | Análisis IA individual (llama al proveedor) | ver |
| 2006 | GET `/api/docente/analizar_grupal` | **global** | Análisis IA grupal | ver; `session_id` explícito |
| 2022 | GET `/api/docente/eventos/<alumno>` | ?session_id | Eventos pedagógicos | ver |
| 2036 | GET `/api/docente/coevaluaciones_asignadas` | global | Coevaluaciones | ver |
| 2082 | GET `/api/docente/resumen_sesion` | global | Resumen | ver |
| 2088 | GET `/api/docente/limpieza_alumnos` | global | Sugerencias de limpieza | ver |
| 2094 | POST `/api/docente/alumno_visibilidad` | body | Oculta/muestra alumnos | editar |
| 2167 | GET `/api/docente/ficha_estado/<alumno>` | ?session_id | Ficha de estado | ver |
| 2209/2224 | GET/POST `/api/docente/evaluacion_coevaluacion/<alumno>` | ?session_id | Evaluación de coevaluación | ver / editar |
| 2256/2285/2321 | GET/POST `/api/docente/evaluacion/<alumno>` (+ `/reabrir`) | ?session_id | Evaluación docente (nota, devolución) | ver / editar |
| 2354 | GET `/api/docente/sugerir_devolucion/<alumno>` | ?session_id | Sugerencia IA de devolución | editar |
| 2394 | GET `/api/docente/sugerir_evaluacion_integral/<alumno>` | ?session_id | Evidencias por criterio de la IA, sin puntajes (las guarda como sugerencia) | editar |
| 2459 | POST `/api/docente/sugerencia_evaluacion/<id>/resolver` | sugerencia | Marca la sugerencia como revisada o descartada; no toca la evaluación | editar sobre `sug.session_id` |

### Socket.IO (app.py)

| Línea | Evento | Qué hace | Permiso |
|---|---|---|---|
| 2702 | `connect` | Docente: `join_room("docentes")` (sala global) | unirse solo a `docentes:<session_id>` de sus actividades |
| 3018 | `chat_docente` | Docente escribe a un alumno (contexto del alumno) | editar sobre la actividad del alumno |

### Módulos aparte

| Archivo | Ruta | Expone / modifica | Permiso |
|---|---|---|---|
| rebuild.py:110 | GET/POST `/rebuild` (docente) | Lista **todas** las actividades (l. 121); configura Rebuild; ve intentos; guarda devoluciones | ver / editar; filtrar listado |
| teacher_pending.py:34 | GET `/pendientes-docentes` | Bandeja **global** de pendientes de todos los cursos | ver; filtrar en la consulta |
| research_draft.py:21 | GET `/docente/investigacion/borrador` | Vista informativa, sin datos de alumnos | cualquier docente |

Total: 44 rutas HTTP, 2 eventos de socket y 3 vistas de módulos. Hoy la única guarda es
`rol_requerido("docente")` = rol en sesión + cuenta válida; ninguna verifica relación con la actividad.

## 2. Resolución del contexto: `_docente_contexto_from_request` (app.py:1397)

Orden: `?session_id` de la petición → actividad propia del alumno consultado → **global**.
Consecuencia: toda ruta con `<alumno_id>` acepta cualquier `session_id` que el cliente envíe. Con
`docente_puede` el chequeo debe hacerse **después** de resolver el contexto, sobre el `session_id`
resultante, y el fallback global debe desaparecer para docentes (si no hay `session_id` válido, 400).

## 3. Configuración activa global (`sesion_activa_id` / `caso_activo_id`)

**Dónde se lee.** `db.get_sesion_activa_id()` y `db.get_caso_activo_id()` (db.py:361-446). Para
alumnos devuelven lo guardado en su propia sesión de login (`_session_int`, solo si `rol == alumno`);
para docentes y tareas de fondo devuelven el valor global de la tabla `configuracion`. Unas 35 funciones
de `db.py` usan ese valor como predeterminado cuando no reciben `session_id`, y en `app.py` las rutas
1211, 1413, 1649, 2011, 2585 y 2651 lo usan directamente.

**Dónde se escribe.**
- `api_docente_activar_trabajo` (app.py:1734) y `activar_sesion` (db.py:560): fijan ambas claves.
- `set_caso_activo` (db.py:383, vía `/docente/casos/activar`): fija `caso_activo_id` **y modifica
  `sesiones_actividad.caso_id` de la sesión activa**, es decir, cambia el caso de una actividad ajena.
- `get_sesion_activa_id` / `get_caso_activo_id` se autocorrigen: si el valor no existe, eligen una
  sesión activa o la primera y lo escriben.
- `/docente/modo_caso` (app.py:2496) escribe `modo_caso_activo`.

**Qué pasa con dos docentes con actividades en curso.** El valor es único para toda la plataforma:
cuando el docente A "activa" su actividad, para B cambian sin aviso:
1. `/api/docente/alumnos`, `/api/docente/analizar_grupal`, `resumen_sesion`, `coevaluaciones_asignadas`
   y `limpieza_alumnos` pasan a mostrar la actividad de A.
2. **`/docente/borrar` vacía la actividad activa global**: B puede borrar la actividad de A creyendo que
   vacía la suya. Mismo riesgo en `/docente/borrar_alumno`.
3. **Corrección (07/10, fase 2):** este punto estaba mal en la versión inicial. Para peticiones de
   alumnos, `get_sesion_activa_id()` / `get_caso_activo_id()` devuelven la actividad guardada en la
   sesión del propio alumno (`_session_int`, db.py:53), así que la sala general, `/api/grupal/historial`
   y las notificaciones de nueva entrega y nuevo alumno usan la actividad real del alumno. El valor
   global solo afecta a las peticiones de docentes y a tareas sin contexto de petición.
4. La asignación de nuevos alumnos no depende del valor global (usa `new_student_default_case`), y el
   trabajo individual con la IA tampoco (usa la sesión del alumno). Esos dos flujos están a salvo.

## 4. Emisiones a la sala global `docentes`

Todas llegan al navegador de **todos** los docentes conectados; el filtrado `perteneceASesionActiva`
es solo del lado del cliente, los datos (identificador del alumno, texto) ya viajaron.

| Línea | Evento | Lleva `session_id` | Contenido |
|---|---|---|---|
| 812 | `notificacion_docente` (alerta del moderador; función retirada el 21/11/2026) | sí | identificador, motivo, frase |
| 1104 | `notificacion_docente` nueva entrega | **global, no el real** | identificador |
| 1142 | `notificacion_docente` evidencia | sí | identificador, etapa |
| 1164 | `notificacion_docente` retención | sí | identificador |
| 2620 | `historial_borrado` | no | — |
| 2688 | `alumno_borrado` | sí | identificador |
| 2720 | `nuevo_alumno` | **global, no el real** | identificador |
| 2938, 2951, 3010 | `chat_ia_update` | sí | **texto completo del mensaje y de la respuesta** |
| 3054, 3065 | `chat_docente_update` | sí | texto del chat docente-alumno |
| 3108 | `chat_docente_update` (coevaluación) | sí | texto de la evaluación entre pares |
| 3130 | `chat_grupal_update` | sí | texto del chat grupal |

Además `join_room("docentes")` en 2707 y `historial_borrado` también a `general` (2619).

## 5. Riesgos que quedan fuera del encargo (para decidir)

- **Casos compartidos.** `/docente/casos/guardar|archivar|activar` edita casos usados por actividades
  de otros docentes (TecnoSur es caso 38 de la sesión 46). Opciones: (a) dejar compartidos y registrar
  quién edita; (b) columna `creado_por` y solo el creador o un administrador edita; (c) congelar el caso
  al crear una actividad (copia). No se implementa en este encargo.
- **Actividad activa global.** Es la causa de los puntos 1 a 3 del §3. Opciones: (a) mínima: que
  `/docente/borrar`, `/docente/borrar_alumno`, `/api/docente/alumnos`, `analizar_grupal`, `resumen_sesion`,
  `coevaluaciones_asignadas` y `limpieza_alumnos` exijan `session_id` explícito y lo verifiquen, y que
  la sala general del alumno use su propia actividad; (b) completa: "actividad seleccionada" por
  docente en su sesión (como ya ocurre con los alumnos) y el valor global solo como compatibilidad.
  Propuesta: (a) dentro de la fase 2, (b) como fase 3 separada.

## 6. Plan propuesto

**Fase 1 (seudónimos)** según el encargo; sin dependencias con lo anterior. Media jornada.

**Fase 2 (permisos)**, en este orden, con commit y pruebas por paso:
1. Migración aditiva: `docentes_actividades`, `auth_administradores`; función `docente_puede`;
   `scripts/asignar_actividades_historicas.py`, `asignar_docente.py`, `alta_administrador.py`.
2. Guarda común `exigir_actividad(accion)` que resuelve el contexto (§2), verifica `docente_puede`
   y responde 403 genérico; aplicada a las 44 rutas y 2 eventos del §1, de a grupos:
   lectura de alumnos → evaluaciones y sugerencias → configuración de actividad → listados filtrados
   en SQL (`trabajos_contactos`, `sesiones`, Rebuild, pendientes) → borrados y activación.
3. Salas por actividad `docentes:<session_id>`: unirse según permisos en `connect`; corregir las dos
   emisiones que usan contexto global (1104, 2720); `historial_borrado` pasa a llevar `session_id`.
4. Panel mínimo de docentes asignados en la configuración de la actividad.
5. Opción (a) del §5 para la actividad global; informe de riesgos restantes.
6. Pruebas parametrizadas (A no ve B; codocente; administrador; salas; idempotencia) en SQLite y PostgreSQL.

**Despliegue.** Migración al reiniciar (patrón `init_db`); correr `asignar_actividades_historicas.py
<correo del responsable actual>` con `--confirm`; alta de un administrador; reiniciar; probar a mano con
dos cuentas docentes antes de fusionar a `master`.

Estimación: fase 1, media jornada; fase 2, dos a tres jornadas con pruebas. No se pasa a producción
hasta tener las pruebas en verde y la prueba manual con dos cuentas.

## 7. Incidente detectado durante la preparación (resuelto)

Al correr `python3 scripts/backup_desarrollo2.py` a mano, sin el `.env` cargado, el script no encontró
`DATABASE_URL`, respaldó el archivo SQLite vacío que quedó en la carpeta (`mensajes_aulas.db`, 0 filas)
y, por la política de una sola copia, **eliminó el único respaldo válido de PostgreSQL**. Se regeneró de
inmediato con `systemctl start desarrollo2-backup.service` (2,17 MB, verificado). Medidas: el script ahora
carga `.env` por sí mismo y se niega a respaldar SQLite si existe `DATABASE_URL`; se eliminó el SQLite vacío.
Conviene revisar la política de una sola copia: un respaldo equivocado la deja sin red.
