# Acceso por correo a solicitud del usuario

El flujo público permite solicitar un enlace desde el ingreso o `/cuenta/acceso`.
No existe un envío masivo ni una tarea de activación programada. Visitar las páginas
no envía mensajes. La autenticación SMTP de mantenimiento tampoco envía mensajes.

- Habilitación: `EMAIL_ACCESS_ENABLED=1`, SMTP con STARTTLS obligatorio y verificación
  de certificado, remitente configurado y `PUBLIC_BASE_URL` fijo HTTPS.
- La contraseña inicial compartida no activa cuentas en este modo. Las contraseñas
  personales ya configuradas conservan validez. No se considera verificado el correo
  de cuentas antiguas solo porque tengan una contraseña personal.
- Enlace con 256 bits aleatorios, huella SHA-256 en servidor, vencimiento de 20 minutos.
  El token viaja en el fragmento del URL, no en los registros HTTP de navegación.
  El navegador lo retira de la barra y lo envía por POST al definir la contraseña.
- Abrir un enlace no lo consume: evita invalidación por lectores de seguridad del correo.
  El POST requiere CSRF; el cambio es de un solo uso e invalida otros enlaces y sesiones.
- Un enlace permite crear/restablecer la contraseña, no abrir automáticamente el aula.
  La asignación y la constancia de privacidad siguen el ingreso ordinario posterior.
- Desde el 06/11/2026 solo se da de alta a un estudiante nuevo si llega con el enlace de
  invitación de una actividad (`/unirse/<código>`, código habilitado). Sin cuenta ni
  invitación: la misma pantalla, pero no se guarda el correo ni se envía nada (queda un aviso
  sin dirección en el registro del servicio). Motivo: programas automáticos cargaban correos
  de terceros y la casilla del proyecto les escribía (181 correos a 159 cuentas sin uso entre
  el 11/10 y el 06/11). `EMAIL_ACCESS_ALTA_ABIERTA=1` vuelve al alta abierta (no recomendado).
  Docentes y estudiantes cargados por el equipo o por el aula virtual no cambian.
- Tope de altas nuevas cada 24 h, aunque haya invitación: 40 por red y 150 en total
  (`EMAIL_ACCESS_ALTA_IP_LIMIT`, `EMAIL_ACCESS_ALTA_GLOBAL_LIMIT`).
- El formulario tiene un campo trampa oculto (`sitio_web`): si llega completo, se responde
  igual que siempre y no se hace nada.
- Docentes requieren alta previa.
  El acceso al buzón no es prueba de identidad civil ni afiliación institucional.
- Límites por hora: tres solicitudes por correo/rol, treinta por IP, doscientas globales.
  Respuesta genérica para no revelar existencia de cuentas. Fallos SMTP dejan un registro
  sin destinatarios, enlaces, claves ni cuerpos del error; revisar el servicio ante avisos
  de falta de entrega. Los límites pueden requerir ajuste para cohortes en una misma red.
- Solicitudes fallidas no cambian contraseñas ni invalidan un enlace previo aún válido.
  Tokens vencidos se limpian con nuevas solicitudes; tokens usados se eliminan.
- No reenviar ni publicar enlaces. Rotar la clave SMTP ante exposición. Guardarla solo
  en configuración privada del servidor, nunca en el repositorio.

Pruebas: `test_email_access.EmailTests` y `EmailPostgresTests` usan correos simulados;
PostgreSQL requiere el clúster temporal protegido por las comprobaciones de la fixture.
La comprobación SMTP sin envío no demuestra llegada a bandeja de entrada: la primera
solicitud real debe verificar entrega y carpeta de spam.
