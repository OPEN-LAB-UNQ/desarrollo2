# Cambios operativos verificados — 30/09/2026 (Argentina)

Este documento registra controles técnicos, no certifica cumplimiento normativo.

## Aplicados

- Contraseña SMTP aleatoria exclusiva rotada mediante el servicio del buzón, sin
  exponerla en el chat. Configuración activa actualizada y autenticación TLS verificada.
- Un único mensaje técnico sin datos estudiantiles fue recibido en el Gmail del
  operador. No hubo envíos masivos ni correos a estudiantes.
- Restauración real del respaldo PostgreSQL en un clúster temporal sin escucha TCP:
  35 tablas recuperadas. Pruebas de ingreso de estudiante y docente con identidades
  sintéticas en la copia restaurada, no en producción. Datos temporales eliminados.
- Aplicación activa como `desarrollo2`, no como root. Código y sistema de solo lectura
  para el servicio; escritura acotada a uploads y temporales. Privilegios adicionales
  prohibidos por systemd. Credenciales legibles solo por root y el grupo de servicio.
- Exportador de acceso individual instalado: salida privada para revisión humana,
  sin contraseñas ni tokens, sin publicación ni envío automático. Siete tests unitarios
  aprobados y comprobación de aislamiento por estudiante en PostgreSQL restaurado.

## Operación y reversión

Configuración: `/etc/systemd/system/desarrollo2.service.d/security.conf`.
Estado previo de propietarios y permisos en
`/var/lib/desarrollo2-privacy/rollback-hardening-20260930/permissions.json`.
Para revertir el aislamiento, retirar únicamente ese drop-in, reponer los permisos
documentados, recargar systemd y reiniciar comprobando HTTP. No restaurar una `.env`
antigua sin conciliar las claves: la contraseña anterior del buzón ya no es válida.

Informes de comprobación en `/var/lib/desarrollo2-privacy/informes/`, acceso root.
El usuario de la aplicación no puede acceder a esos informes ni a los respaldos.

## Pendientes que no se sustituyen con código

- Formalización de roles con [RESPONSABLE DEL TRATAMIENTO], bases jurídicas, contratos y transferencias.
- Decisión y ejecución institucional de la evaluación de impacto cuando corresponda.
- Plazo de archivo académico de notas/entregas y aprobación del proyecto de investigación.
- Circuito institucional para derechos e incidentes y reemplazo durante ausencias.
- MFA del correo sin verificar; segmentación de permisos por cursada antes de sumar docentes.
- El exportador requiere revisión y entrega humana segura; no es autoservicio de derechos.

No se alteraron notas, entregas o conversaciones ni se activó la investigación.

## Respaldos: decisión del operador

El operador informa que el servidor ya conserva los últimos treinta días y solicita
no añadir otra copia externa. Se cancela esa ampliación y no se modifica ni ejecuta
la rotación de respaldos en este cierre. La cobertura del respaldo del proveedor
no fue comprobada aquí y debe distinguirse del respaldo local de la aplicación.
Al recuperar una configuración antigua, conciliar la contraseña SMTP rotada.
