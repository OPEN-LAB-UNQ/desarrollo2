# Operación de privacidad — 30/09/2026

> **Modelo de ejemplo.** Cada institución que instale Desarrollo2 debe completarlo con sus responsables y validarlo. No compromete a los autores del programa.

## Alcance

Procedimientos preparados el 30/09/2026: [derechos](PROCEDIMIENTO_DERECHOS.md),
[incidentes](PROCEDIMIENTO_INCIDENTES.md), [inventario](REGISTRO_TRATAMIENTOS.md)
y [riesgos y comprobaciones](RIESGOS_PRIVACIDAD.md). Requieren validación institucional;
no son una certificación ni automatizan la atención. Las plantillas de registro están
en `PLANTILLAS_REGISTROS_PRIVACIDAD.json`, sin expedientes reales. Guardar los casos
y reportes en `/var/lib/desarrollo2-privacy/`, restringido y fuera del código publicado.

Institución indicada como responsable por la coordinación, pendiente de confirmación institucional formal. Aviso versionado y constancia de lectura (no consentimiento general), canal de derechos, conservación de doce meses desde el cierre documentado. Hay cuentas individuales y acceso inicial/recuperación por correo a solicitud del usuario. No se afirma cumplimiento jurídico integral del RGPD.

La base de legitimación, los acuerdos entre universidades, contratos con proveedores y transferencias internacionales, plazos de archivo académico y las competencias institucionales deben ser validados por [RESPONSABLE DEL TRATAMIENTO]. No registrar consentimientos históricos que no existen. La constancia identifica la cuenta utilizada, no autentica fehacientemente al titular.

## Aviso y recepción de solicitudes

`privacy.py` conserva versión, SHA-256 y plantilla íntegra del aviso. Todo cambio de la plantilla exige incrementar `NOTICE_VERSION`. El ingreso exige lectura, versión vigente y token de formulario; las sesiones previas pueden confirmar desde Privacidad sin perder su trabajo. La tabla `privacy_acknowledgments` no incorpora IP ni autorizaciones publicitarias.

Referente operativo: [responsable designado por la institución]. Canal confirmado por el referente el 30/09/2026: [correo de contacto], para solicitudes de derechos y avisos de incidentes. No implica designación de DPO ni sustituye la formalización institucional. La coordinación debe registrar recepción, actividad, identidad verificada con lo mínimo necesario, pedido, responsable de respuesta y fecha de cierre en un registro institucional de acceso restringido. En solicitudes de acceso, excluir datos de terceros. No eliminar calificaciones ni documentación sujeta a conservación institucional por un pedido informal. Revisar también exportaciones, proveedores y copias; conservar sólo lo necesario para documentar la atención. No hay envío automático de respuestas a solicitudes de derechos ni exportaciones de datos por correo. Los enlaces de acceso solicitados sí se envían conforme a `EMAIL_ACCESS.md`.

Los avisos de incidentes deben ser breves y no incluir contraseñas, enlaces de acceso ni historiales completos de terceros. Por decisión expresa del 30/09/2026, [responsable designado por la institución] es el único referente operativo y receptor inicial; no se designaron otros destinatarios ni se habilitaron avisos automáticos. La centralización de la recepción no excluye las comunicaciones institucionales o legales que correspondan: ante un incidente debe evaluar y documentar el riesgo, la normativa aplicable, la necesidad de informar al responsable institucional, a autoridades y a personas afectadas, así como los plazos de esas comunicaciones. No se declara suficiente avisar únicamente al referente para cumplir todas las obligaciones. Continúa pendiente validar el procedimiento de respuesta y comunicaciones. El buzón debe tener acceso restringido, contraseña exclusiva y segundo factor; estas protecciones y su encuadre institucional no se verificaron desde la plataforma.

## Conservación

`sesiones_actividad.retencion_dias` sigue siendo el parámetro pedagógico de comprobación diferida: NO se reutiliza para privacidad. `privacy_retention` es el registro independiente del cierre real, vencimiento, operador, fundamento y excepción.

El servicio `desarrollo2-privacy-review` ejecuta diariamente un informe sólo de lectura. No programa borrado desatendido. El operador revisa el informe en el journal; no se envían notificaciones externas.

```sh
cd /home/desarrollo2
/usr/bin/python3 scripts/privacy_retention.py report
```

Para registrar el cierre: usar `register-close --activity ID --closed-at FECHA_ISO_CON_ZONA --reason MOTIVO --operator RESPONSABLE --confirm`. No copiar fechas de ejemplo a producción. Una excepción se documenta con `--hold-reason MOTIVO`; modificarla exige revisar el registro completo y volver a confirmar. El estado activo/inactivo no sustituye el cierre académico y no se modifica por este comando.

Para depurar: actividad inactiva, doce meses cumplidos, ausencia de excepción y evaluaciones pendientes, fechas válidas, sin actividad posterior al cierre. Obtener `plan_sha256` del informe; ejecutar una copia automática consistente y verificada; revisar el alcance y recién entonces usar `apply --activity ID --plan-sha256 HUELLA --backup-dir DIRECTORIO_AUTOMATICO --operator RESPONSABLE --confirm`. La copia debe ser íntegra y tener menos de 24 horas. Nunca ejecutar en bloque sin revisión.

Se eliminan sólo `mensajes`, `eventos_pedagogicos`, `analisis_grupales` de la actividad y el campo `produccion_inicial` con su fecha en `evidencias_aprendizaje`. Se preservan entregas, notas, devoluciones de evaluación, reflexiones, fuentes, comprobaciones, validaciones y Rebuild. Registros sin actividad o sin fechas y adjuntos externos requieren revisión individual; no se barren indiscriminadamente. El plan no imprime nombres ni textos. La aplicación vuelve a calcularlo bajo bloqueo transaccional y deja auditoría de cantidades, fecha, operador y copia de respaldo.

## Copias y restauración

**Política vigente desde el 30/09/2026:** conservar únicamente el respaldo automático
más reciente verificado. Generación diaria; eliminar el anterior solo tras completar
y verificar el nuevo. Si falla, no purgar el último válido. El proceso utiliza un
bloqueo compartido para evitar ejecuciones simultáneas. Ya no rige el plazo de 30 días.
El aviso público se actualiza a la versión `2026-09-30.10`. Las constancias anteriores
se preservan, sin convertirlas en aceptación de la versión nueva.

El 12/10/2026 el aviso pasa a la versión `2026-10-12.1`: el apartado 4 informa que, en una coevaluación,
el compañero asignado puede leer el recorrido del estudiante, incluido su chat con el docente. Se vuelve a pedir
la constancia: en el ingreso y, para sesiones abiertas, con el aviso no bloqueante de `_privacy_notice.html`.
El mismo día pasa a `2026-10-12.2`: el apartado 4 deja de decir que el acceso docente no está segmentado por curso
(falso desde los permisos por actividad del 07/10) y explica responsable, codocente y administración; el aviso usa
«aplicación» en lugar de «plataforma». Pocas personas habían confirmado la `.1`, que estuvo publicada unos minutos.

La reducción inicial autorizada elimina los 28 respaldos anteriores, conservando
`automatico/20260930T224414094055Z`. El acta se guarda en
`/var/lib/desarrollo2-privacy/informes/automatic-single-retention-20260930.json`.
Se pierde la recuperación a estados anteriores no incluidos en la copia restante.
La verificación de checksum/catálogo no equivale a un simulacro completo de restauración.

### Historial previo a la reducción a una copia

Las copias automáticas rotan a los 30 días. El recolector sólo actúa sobre sus directorios fechados y no sigue enlaces simbólicos. El 30/09/2026, a las 20:04 hora argentina, se eliminaron por autorización expresa las 85 entradas extraordinarias inventariadas (362 archivos, 649.436.134 bytes), tras verificar un respaldo PostgreSQL reciente. Los 29 respaldos automáticos quedaron intactos. Las versiones históricas eliminadas no son recuperables desde esas copias; el respaldo vigente permite recuperación de su propio estado, no de cada versión eliminada. Se conserva únicamente, fuera de automáticos, el respaldo documental de esta revisión `privacy_ops_20260930T230128Z`, sin base de datos ni credenciales. Plan y acta de eliminación: `/var/lib/desarrollo2-privacy/informes/extraordinary-deletion-*-20260930.json`. La operación no acredita borrado seguro del soporte físico ni depuración de copias externas o de otros directorios. La tabla auxiliar histórica con seis registros sigue pendiente de revisión: no se modificó la base de datos.

Antes de restaurar una copia, preservar/exportar el registro actual `privacy_retention` y `privacy_purge_audit` en almacenamiento restringido, restaurar aislado y reaplicar las depuraciones previas antes de abrir el servicio. No restaurar sin esta conciliación. El aviso aclara la demora de rotación y los límites de copias históricas; no promete borrado instantáneo de todas las copias.

## Validaciones institucionales pendientes

- Confirmación formal de responsabilidad y base jurídica por la institución; no asignación de DPO ficticio.
- Plazos institucionales para notas, entregas, constancias de lectura y solicitudes de derechos.
- Acuerdos con proveedores y garantías de transferencias; el aviso no las sustituye.
- Se registraron 39 cierres administrativos autorizados el 30/09/2026, con vencimiento el 30/09/2027. Quedan abiertas TecnoSur, Origen Cercano y Viandas Raíz. Sin eliminación de registros académicos ni modificación de notas. La aparición de actividad posterior bloquea la depuración y requiere revisar el cierre; el registro no sustituye controles de bloqueo académico. Las 85 copias extraordinarias inventariadas fueron eliminadas por autorización posterior. Continúan pendientes los plazos de archivo académico y la revisión de la tabla auxiliar histórica.
- La identificación individual ya está implementada. Continúa pendiente segmentar técnicamente el acceso docente por cursada antes de ampliar el equipo.

## Formulario de contacto (09/10/2026)

La presentación pública tiene un formulario para instituciones interesadas. Guarda nombre, institución, correo y mensaje
en `contactos_institucionales` y avisa por correo al buzón configurado en `CONTACTO_DESTINO` (`.env`). El listado está en
`/docente/contactos`, solo para administradores. Si alguien pide que se borre su consulta, se elimina la fila por id.

El 27/12/2026 el aviso pasa a la versión `2026-12-27.1`: en una coevaluación, el compañero asignado deja de ver
el chat del estudiante con el docente. Se vuelve a pedir la constancia.
