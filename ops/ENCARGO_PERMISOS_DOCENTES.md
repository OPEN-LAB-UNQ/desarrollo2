# Encargo: permisos entre docentes y actividades, y estabilidad de seudónimos

## Contexto
Desarrollo2 es una plataforma educativa en Flask + Flask-SocketIO, con soporte para
SQLite y PostgreSQL (ver db_backend.py). Las cuentas docentes ya son individuales
(account_auth.py, tabla auth_accounts), pero no existe relación entre docente y
actividad: cualquier docente con cuenta ve y modifica todas las actividades.
El diagnóstico previo está en INFORME_PERMISOS_REBUILD.md (la parte sobre
DOCENTE_PASSWORD está desactualizada: esa contraseña común ya no existe).

## Reglas generales
- Migraciones solo aditivas e idempotentes, compatibles con SQLite y PostgreSQL,
  siguiendo el patrón existente en db.py (CREATE TABLE IF NOT EXISTS, verificación
  de columnas antes de ALTER TABLE). Nunca borrar ni reescribir datos existentes.
- No modificar la lógica pedagógica, los prompts ni el comportamiento de la IA.
- Las pruebas actuales deben seguir pasando. Cada cambio lleva pruebas nuevas.
- Un registro de cambios en git separado por fase, con mensaje en español.
- Todo texto visible para personas usuarias, en español.
- Ante una decisión de diseño no prevista acá: detenerse y preguntar.

## Fase 0 — Inventario y plan (NO modificar código)
1. Listar todas las rutas HTTP y todos los eventos de Socket.IO que exigen rol
   docente (rol_requerido("docente"), _docente_contexto_from_request, o que leen
   session_id / caso_id de la petición).
2. Para cada una indicar: qué datos expone o modifica, y qué permiso necesitará
   (ver, editar o administrar).
3. Identificar dónde se lee y se escribe la configuración global
   sesion_activa_id y caso_activo_id (tabla configuracion), y explicar qué pasa
   si dos docentes tienen actividades en curso al mismo tiempo.
4. Identificar todas las emisiones a la sala "docentes".
5. Presentar el inventario y el plan, y ESPERAR aprobación antes de seguir.

## Fase 1 — Estabilidad de los seudónimos
Problema: si falta FLASK_SECRET_KEY, app.py genera una clave aleatoria en cada
reinicio, y los seudónimos (seudonimo_ia y el cálculo en la exportación de
investigación) cambian entre reinicios.
1. Fuera del modo de pruebas, la aplicación no debe arrancar sin FLASK_SECRET_KEY:
   error claro en el registro y salida, en lugar de una advertencia.
2. Nueva variable opcional SEUDONIMO_SECRETO. Si no está definida, usar
   FLASK_SECRET_KEY, de modo que los seudónimos actuales no cambien. Así, rotar
   la clave de sesión en el futuro no rompe la continuidad de los seudónimos.
3. Centralizar el cálculo en una sola función, conservando EXACTAMENTE el formato
   actual de cada salida (seudonimo_ia con prefijo "estudiante-"; la exportación
   con 12 caracteres hexadecimales sin prefijo), para que las exportaciones ya
   hechas sigan siendo comparables.
4. Pruebas: mismo seudónimo con la misma clave tras recrear la aplicación;
   seudónimos idénticos a los actuales con FLASK_SECRET_KEY y sin SEUDONIMO_SECRETO;
   la aplicación no arranca sin clave fuera de las pruebas.
5. Documentar SEUDONIMO_SECRETO en ops/MINIMIZACION_IA.md o ops/PRIVACIDAD.md.

## Fase 2 — Permisos entre docentes y actividades (opción 2 del informe)
### Modelo de datos
- Tabla docentes_actividades: id, docente_id (referencia a auth_accounts.id),
  session_id (referencia a sesiones_actividad.id), permiso ('responsable' o
  'codocente'), asignado_en, asignado_por. Unicidad del par (docente_id, session_id)
  e índice por session_id.
- Tabla auth_administradores (account_id), para un rol administrador separado
  sin modificar auth_accounts.

### Regla central
- Una única función docente_puede(account_id, session_id, accion), con accion en
  'ver', 'editar' o 'administrar'.
  - responsable: todo, incluido gestionar codocentes y eliminar la actividad.
  - codocente: ver y editar; no gestiona asignaciones ni elimina la actividad.
  - administrador: todo, sobre todas las actividades.
- La identidad sale siempre de account_auth.current_account(), nunca de un nombre
  escrito ni de campos de registro como "docente" o "teacher".
- Sin permiso: respuesta 403 con mensaje genérico, sin revelar datos de la actividad.

### Aplicación
- Aplicar docente_puede en TODAS las superficies del inventario de la fase 0, como
  mínimo: /docente y el listado, creación, activación y configuración de casos y
  sesiones; resúmenes, fichas, historial, evidencias, entregas, validaciones y
  evaluaciones; exportaciones docentes, diversidad y sugerencias de IA; Rebuild
  (configuración, intentos y devoluciones); /pendientes-docentes, que debe mostrar
  solo lo de las actividades propias.
- Los listados se filtran en la consulta, no después en la plantilla.
- Al crear una actividad, quien la crea queda como responsable, en la misma transacción.
- Notificaciones en tiempo real: reemplazar la sala global "docentes" por una sala
  por actividad ("docentes:<session_id>"). Al conectarse, el docente se une solo a
  las salas de las actividades en las que tiene permiso. Revisar cada emisión
  existente, incluidas las que hoy no llevan session_id.
- Casos: por ahora siguen compartidos. Informar qué riesgos quedan (por ejemplo,
  un docente que edita un caso usado en la actividad de otro) y proponer opciones,
  sin implementarlas.
- Actividad activa global (sesion_activa_id / caso_activo_id): un docente solo
  puede activar actividades sobre las que tiene permiso. Si la fase 0 muestra que
  ese valor global afecta a estudiantes de otros docentes, informarlo con opciones,
  sin implementar el cambio de fondo.

### Gestión de asignaciones
- scripts/asignar_actividades_historicas.py <correo>: asigna como responsable
  todas las actividades existentes sin asignación. Por defecto solo muestra qué
  haría; aplica con --confirm (mismo estilo que scripts/alta_docente.py).
  Idempotente. No inferir responsables por quién corrigió último.
- scripts/asignar_docente.py <correo> <session_id> --permiso codocente|responsable
  y scripts/alta_administrador.py <correo>, con el mismo estilo.
- En la configuración de cada actividad, un panel mínimo para el responsable:
  ver docentes asignados, agregar codocente por correo (debe existir la cuenta
  docente) y quitar codocentes. Con la misma protección CSRF que los formularios
  existentes.
- Actividades sin asignación: visibles solo para administradores.

### Pruebas
- Docente A no puede ver ni modificar la actividad de B en NINGUNA superficie del
  inventario (prueba parametrizada sobre la lista de rutas).
- Codocente puede ver y editar, pero no gestionar asignaciones ni eliminar.
- Administrador accede a todo.
- Aislamiento de salas: A no recibe notificaciones de las actividades de B.
- La creación asigna responsable; la migración y los scripts son idempotentes.
- Pruebas equivalentes en PostgreSQL, siguiendo el patrón de
  test_rebuild_postgres.py (se omiten si no hay psycopg2).

## Cierre
- Actualizar INFORME_PERMISOS_REBUILD.md indicando qué quedó resuelto y qué no.
- Actualizar ops/REGISTRO_TRATAMIENTOS.md con el nuevo control de acceso.
- Entregar un resumen final: tablas nuevas, rutas y eventos protegidos, scripts
  nuevos, pasos de despliegue y decisiones pendientes.
