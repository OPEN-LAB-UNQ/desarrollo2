# Seguridad de Desarrollo2

## Cómo reportar una vulnerabilidad

Escribí en privado a <maximiliano.perez@unq.edu.ar> indicando la versión, el componente, el impacto y los pasos para reproducirla con datos ficticios. También se puede usar «Report a vulnerability» (Security Advisory privado) en el repositorio, si está habilitado.

No envíes credenciales ni datos de estudiantes, y no publiques detalles de una falla abierta en *issues* o *pull requests*.

## Cuidados para quien instala

- Usar `EMAIL_ACCESS_ENABLED=1`: cada persona ingresa con su propia contraseña, que define con un enlace por correo, o desde el aula virtual con LTI. No usar claves compartidas en cursos con datos reales.
- Generar valores propios y largos para `FLASK_SECRET_KEY` y `SEUDONIMO_SECRETO`, y guardar `.env` fuera del control de versiones con permisos restringidos.
- Publicar la aplicación solo con HTTPS, detrás de un servidor web que envíe la dirección real de cada visitante (ver [la guía de instalación](docs/INSTALACION.md)).
- Mantener actualizadas las dependencias y los recursos del navegador, registrar sus huellas en `static/vendor/manifest.json` y repetir las pruebas en un entorno aislado antes de publicar. Revisar `requirements.txt` con `pip-audit` después de cada actualización.
- La aplicación envía una política de seguridad de contenido que solo admite los scripts propios. Si se agregan scripts o controles en las plantillas, probarlos en el navegador.
