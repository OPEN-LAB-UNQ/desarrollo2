# Permisos entre docentes y actividades — despliegue y decisiones

Rama `permisos-docentes`, 07/10/2026. Fases 1 y 2 de `ENCARGO_PERMISOS_DOCENTES.md`.

## Qué cambia para quien usa la plataforma

- Cada actividad tiene docentes asignados: **responsable** (ve, edita, administra: vaciar, activar, sumar o quitar
  codocentes) y **codocente** (ve y edita). Un **administrador** accede a todo.
- Una actividad sin docentes asignados solo la ve un administrador.
- Quien crea una actividad queda como responsable.
- Los avisos en tiempo real llegan solo a los docentes de esa actividad.
- Vaciar una actividad o borrar un alumno exige indicar la actividad; ya no actúa sobre "la activa".
- Panel "Docentes de la actividad" en la configuración de cada actividad.

## Tablas nuevas (aditivas, idempotentes)

`docentes_actividades` (docente_id, session_id, permiso, asignado_en, asignado_por; único por par, índice por actividad)
y `auth_administradores` (account_id). Se crean al arrancar la app (`permisos.ensure_schema`) o al correr cualquier script.

## Scripts

```sh
cd /home/desarrollo2
python3 scripts/asignar_actividades_historicas.py <correo docente>        # muestra; --confirm aplica
python3 scripts/asignar_docente.py <correo> <session_id> --permiso codocente --confirm
python3 scripts/alta_administrador.py <correo> --confirm
```

## Pasos de despliegue (no ejecutados todavía)

1. En `master`, fusionar la rama: `git merge permisos-docentes` (o desplegar desde la rama).
2. Asignar las actividades históricas al responsable actual y dar de alta un administrador:
   `asignar_actividades_historicas.py <correo> --confirm` y `alta_administrador.py <correo> --confirm`.
   Sin este paso, tras el reinicio ningún docente ve ninguna actividad.
3. `systemctl restart desarrollo2` (la migración corre al arrancar).
4. Probar a mano con dos cuentas docentes: una responsable de una actividad y otra sin asignación.
5. Pedir a los docentes que recarguen el panel (`docente_core.js` cambió de versión).

## Decisiones pendientes (no implementadas a propósito)

- **Casos compartidos.** Cualquier docente puede editar o archivar un caso que usa la actividad de otro; se registra
  quién lo hizo. Opciones: columna `creado_por` y edición solo del creador o un administrador; o copia del caso al
  crear la actividad.
- **Actividad activa global.** Sigue existiendo (`sesion_activa_id` / `caso_activo_id`): el panel de un docente abre
  en la actividad activa global y, si no tiene permiso sobre ella, ve listas vacías hasta elegir una suya. Activarla
  exige permiso de administración sobre esa actividad. La solución de fondo es una "actividad seleccionada" por
  docente en su sesión (fase 3).
- **Crear actividad la activa globalmente** (comportamiento previo, conservado).
- **Protección CSRF del panel:** las API del panel docente usan JSON con cookie `SameSite=Lax`, igual que las
  existentes; los formularios con token (login, privacidad, Rebuild) no cambian.
