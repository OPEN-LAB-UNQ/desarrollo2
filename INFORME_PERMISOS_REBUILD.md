# Permisos entre docentes — revisión del 28/09/2026

## Resultado

No existe una relación de autorización docente-actividad en el código revisado.
No se implementó una restricción parcial en Rebuild ni se alteraron tablas existentes.

- `app.py:login` valida una contraseña docente común (`DOCENTE_PASSWORD`) y guarda el
  nombre ingresado en la sesión. No autentica una cuenta individual con identidad estable.
- `rol_requerido` comprueba solamente el rol de la sesión.
- `db.py:_session_int` y el comentario sobre contexto explícito evitan seleccionar
  accidentalmente otro curso: son selección de contexto, no permisos de acceso.
- `_docente_contexto_from_request` acepta actividades por identificador, sin responsable.
- `sesiones_actividad` no declara una columna de propietario/responsable.
- Los campos `docente` en evaluaciones y `teacher` en Rebuild registran quién realizó
  una acción; no son asignaciones de acceso ni pueden usarse como tales.

## Opciones (no ejecutadas)

1. Responsable único: cuentas docentes con identificador verificado y columna
   `docente_responsable_id` en `sesiones_actividad`, clave foránea e índice. Migración
   aditiva, asignación explícita de actividades históricas y política para las no asignadas.
   Simple, pero insuficiente para equipos con varios docentes por curso.
2. Tabla de asignaciones: cuentas docentes verificadas y tabla `docentes_actividades`
   con docente_id, session_id y permiso, claves foráneas y unicidad del par.
   Requiere cargar responsables/codocentes y definir un rol administrador separado.
   Es la opción más flexible para múltiples instituciones.
3. Modelo de cursos: tablas cursos, membresías docentes y relación curso-actividad.
   Migración más amplia, útil para múltiples comisiones e instituciones y permisos heredados.

En todos los casos se necesita reemplazar la identidad libre + contraseña común por
autenticación individual. Filtrar por un nombre escrito libremente no sería un límite
de seguridad fiable. No se puede inferir propiedad por el último docente que corrigió.

## Otras superficies que deben aplicar la misma política

- `/docente` y listado/creación/activación/configuración de casos y sesiones.
- APIs de resúmenes, fichas, historial, evidencias, entregas, validaciones y evaluaciones.
- Exportaciones docentes, diversidad y sugerencias de IA.
- `/pendientes-docentes`, actualmente una bandeja global.
- Acciones de ocultar/borrar y administración de actividades.
- Eventos Socket.IO, sala global `docentes` y envío/recepción de mensajes.
- Rebuild: listado, configuración, intentos, contraste y devoluciones.

Implementar la política centralmente y probar acceso horizontal entre dos docentes,
incluyendo URL directa, POST manipulado y WebSocket. No alcanza con ocultar opciones
en la interfaz. Hasta entonces los docentes autenticados mantienen el acceso global actual.

## Configuración de fechas

`REBUILD_TIMEZONE` define la zona de visualización; por defecto
`America/Argentina/Buenos_Aires`. Puede cambiarse a `America/Bogota`.
Rebuild continúa almacenando fechas UTC con offset. Las fechas de mensajes/entregas
históricos creadas por `db.ahora()` carecen de offset: se interpretan con
`REBUILD_LEGACY_TIMEZONE` (por defecto Buenos Aires, zona del servidor inspeccionado).
Esta conversión es de lectura; no reescribe datos ni cambia `db.ahora()`.

## Actualización 07/10/2026 — qué quedó resuelto

Implementado en la rama `permisos-docentes` (fases 1 y 2 de `ops/ENCARGO_PERMISOS_DOCENTES.md`):

- **Identidad individual**: ya no existe `DOCENTE_PASSWORD`; cada docente tiene cuenta (`auth_accounts`) y la
  identidad sale de `account_auth.current_account()`, nunca de un nombre escrito.
- **Relación docente-actividad** (opción 2): tabla `docentes_actividades` (responsable / codocente) y
  `auth_administradores`. Regla única `permisos.docente_puede(conn, cuenta, actividad, acción)`.
- **Aplicada en todas las superficies** del inventario (`ops/FASE0_INVENTARIO_PERMISOS.md`): 44 rutas, chat
  docente por socket, Rebuild y bandeja de pendientes. Sin permiso: 403 genérico.
- **Listados** filtrados por permiso; vaciar actividad y borrar alumno exigen actividad explícita y rol de administración.
- **Notificaciones en tiempo real**: sala por actividad (`docentes:<id>`) más `docentes:admin`; ya no existe la sala global.
- **Panel** "Docentes de la actividad": el responsable ve, suma y quita codocentes.
- **Pruebas**: `test_permisos.py`, `test_permisos_postgres.py` (clúster temporal) y `test_permisos_rutas.py` (la app real
  sobre SQLite temporal: A no ve ni modifica lo de B; codocente; administrador; salas; creación asigna responsable).

Sigue pendiente: casos compartidos (cualquier docente edita cualquier caso; se registra quién) y la "actividad activa
global" (ver `ops/PERMISOS_DOCENTES.md`, decisiones pendientes).
