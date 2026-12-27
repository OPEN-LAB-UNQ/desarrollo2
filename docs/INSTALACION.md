# Guía de instalación

Pasos para poner Desarrollo2 en un servidor propio. Los ejemplos suponen Linux, la carpeta `/home/desarrollo2` y el dominio `desarrollo2.su-institucion.edu`.

> Instalar el código no resuelve las obligaciones de protección de datos ni de inteligencia artificial de cada institución. Antes de usarlo con estudiantes, ver [Antes de abrir a estudiantes](#9-antes-de-abrir-a-estudiantes).

## 1. Qué preparar

| Componente | Para qué | Probado con |
| --- | --- | --- |
| Python | Ejecutar la aplicación | 3.11 |
| PostgreSQL | Base de datos | 13 (o posterior) |
| Redis | Límites de uso | 6.2 (o posterior) |
| nginx u otro servidor web con HTTPS | Publicar la aplicación y sus WebSockets | — |
| Servicio de correo SMTP con STARTTLS | Enlaces para crear o recuperar la contraseña | — |
| Proveedor de IA compatible con la API de OpenAI | Respuestas de la IA | — |

## 2. Código y dependencias

```bash
sudo useradd --system --home /home/desarrollo2 --shell /sbin/nologin desarrollo2
sudo git clone https://github.com/OPEN-LAB-UNQ/desarrollo2.git /home/desarrollo2
cd /home/desarrollo2
sudo python3.11 -m venv .venv
sudo .venv/bin/pip install -r requirements.txt
sudo mkdir -p uploads
sudo chown desarrollo2:desarrollo2 uploads
```

## 3. Base de datos PostgreSQL

Crear un usuario y una base vacía:

```bash
sudo -u postgres createuser --pwprompt desarrollo2
sudo -u postgres createdb --owner desarrollo2 desarrollo2
```

No hay que correr ningún script SQL: **la aplicación y los comandos de `scripts/` crean las tablas que faltan** la primera vez que se ejecutan. La conexión se indica en `DATABASE_URL`:

```
DATABASE_URL=postgresql://desarrollo2:CLAVE@127.0.0.1:5432/desarrollo2
```

Si la contraseña tiene caracteres especiales (`@`, `:`, `/`, `#`), hay que codificarlos en la dirección.

Sin `DATABASE_URL`, la aplicación usa un archivo SQLite. Sirve para pruebas locales, no para una instalación en uso.

## 4. Variables de entorno

```bash
sudo cp .env.example .env
sudo chown root:desarrollo2 .env
sudo chmod 640 .env
sudo nano .env
```

### Obligatorias

| Variable | Contenido |
| --- | --- |
| `FLASK_SECRET_KEY` | Clave larga y propia. **Sin ella la aplicación no arranca.** Generar con `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATABASE_URL` | Conexión a PostgreSQL |
| `PUBLIC_BASE_URL` | Dirección pública **con `https://`**. Va en los enlaces del correo y en LTI |
| `EMAIL_ACCESS_ENABLED` | `1`. Cada persona define su contraseña con un enlace por correo |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` | Datos del correo |
| `SMTP_STARTTLS` | `true` (se exige STARTTLS y un certificado válido) |
| `CONTACTO_DESTINO` | Correo que recibe el formulario de contacto. Si no se define, no se envía correo: las consultas quedan guardadas en `/docente/contactos` |

### Para la IA

| Variable | Contenido |
| --- | --- |
| `OPENAI_API_KEY` | Clave del proveedor. La aplicación arranca sin ella, pero la IA no responde |
| `OPENAI_MODEL` | Modelo (por defecto `gpt-4o-mini`) |
| `OPENAI_BASE_URL` | Opcional: servidor propio compatible con la API de OpenAI |
| `OPENAI_MODEL_PUNTAJE`, `OPENAI_MODEL_JUICIO` | Modelo del juicio docente (por defecto `gpt-5.4-mini`). **Con un servidor propio, definir las dos con un modelo que ese servidor tenga.** |
| `OPENAI_RAZONAMIENTO_PUNTAJE`, `OPENAI_RAZONAMIENTO_JUICIO` | Esfuerzo de razonamiento (`low` por defecto solo con `gpt-5.4-mini`; vacío lo apaga) |

### IA propia con Jan

[Jan](https://jan.ai) corre modelos en una computadora propia y ofrece una API compatible con la de OpenAI. Sirve para que las conversaciones no salgan de la institución. Esta configuración todavía **no la probamos con la versión publicada**: conviene ensayarla antes de usarla con estudiantes.

1. En Jan, descargar un modelo.
2. En **Settings → Local API Server**, definir una clave en **Configuration → API Key**, elegir el modelo y pulsar **Start Server**. La dirección por defecto es `http://127.0.0.1:1337/v1`.
3. En el `.env` de Desarrollo2, con el identificador del modelo en las tres variables de modelo:

```
OPENAI_BASE_URL=http://127.0.0.1:1337/v1
OPENAI_API_KEY=la-clave-definida-en-Jan
OPENAI_MODEL=identificador-del-modelo
OPENAI_MODEL_PUNTAJE=identificador-del-modelo
OPENAI_MODEL_JUICIO=identificador-del-modelo
```

4. Reiniciar Desarrollo2.

Tener en cuenta:

- La dirección `127.0.0.1` solo sirve si Jan corre **en la misma máquina que Desarrollo2**. Si está en otra, hay que unirlas por una red privada o una VPN; no exponer la API de Jan a internet.
- El cambio vale para **toda la instalación**, no para cada estudiante.
- Un modelo pequeño puede tardar más (la aplicación espera hasta 60 segundos) y responder peor. Revisar en especial las funciones que arman análisis o puntajes sugeridos.
- El dictado por voz necesita un servicio de transcripción, que esta configuración no incluye: dejar `VOZ_ACTIVA` apagada. (La lectura en voz alta la hace el navegador.)

### Recomendadas y opcionales

`RATELIMIT_STORAGE_URI` (por ejemplo `redis://127.0.0.1:6379/0`) y `SEUDONIMO_SECRETO` son recomendables. El resto está comentado en [`.env.example`](../.env.example), con su valor por defecto. No cambiar `SEUDONIMO_SECRETO` (ni, si no está definida, `FLASK_SECRET_KEY`) una vez en uso: cambian los seudónimos.

## 5. Primer docente y primera actividad

Una instalación nueva no tiene cuentas ni actividades. Desde la carpeta del proyecto:

```bash
cd /home/desarrollo2
# 1. Alta de la cuenta docente (sin --confirm solo muestra qué haría)
sudo .venv/bin/python scripts/alta_docente.py docente@su-institucion.edu --confirm
# 2. Opcional: rol de administración (ve y gestiona todas las actividades)
sudo .venv/bin/python scripts/alta_administrador.py docente@su-institucion.edu --confirm
# 3. Primera actividad, con esa persona como responsable
sudo .venv/bin/python scripts/crear_actividad.py docente@su-institucion.edu --titulo "Mi primera actividad" --confirm
```

La actividad nace con un caso de ejemplo («Caso Inicial») que se edita en el panel docente, pestaña **Administración**.

El docente no recibe una contraseña: entra a `https://desarrollo2.su-institucion.edu/cuenta/acceso`, escribe su correo y recibe un enlace (vence a los 20 minutos) para definirla.

Otros comandos: `scripts/asignar_docente.py` (sumar o quitar codocentes) y `scripts/asignar_actividades_historicas.py`.

## 6. Servicio y servidor web

### systemd

Crear `/etc/systemd/system/desarrollo2.service`:

```ini
[Unit]
Description=Desarrollo2
Wants=postgresql.service redis.service
After=network.target postgresql.service redis.service

[Service]
User=desarrollo2
Group=desarrollo2
WorkingDirectory=/home/desarrollo2
Environment=PYTHONDONTWRITEBYTECODE=1
RuntimeDirectory=desarrollo2
ExecStart=/home/desarrollo2/.venv/bin/gunicorn -c /home/desarrollo2/gunicorn.conf.py --no-control-socket --worker-class gthread --threads 100 --workers 1 --bind 127.0.0.1:5102 --timeout 180 --graceful-timeout 15 app:app
Restart=always
TimeoutStopSec=30
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=/home/desarrollo2/uploads

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now desarrollo2
```

Usar **un solo proceso** (`--workers 1`) con varios hilos: la comunicación en tiempo real lo requiere.

### nginx

```nginx
server {
    listen 443 ssl;
    server_name desarrollo2.su-institucion.edu;
    ssl_certificate     /etc/letsencrypt/live/desarrollo2.su-institucion.edu/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/desarrollo2.su-institucion.edu/privkey.pem;
    client_max_body_size 10m;

    location / {
        proxy_pass http://127.0.0.1:5102;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_buffering off;
        proxy_read_timeout 300s;
    }
}

server {
    listen 80;
    server_name desarrollo2.su-institucion.edu;
    return 301 https://$host$request_uri;
}
```

`X-Real-IP` es necesario para que los límites de intentos se apliquen a cada visitante y no a todos juntos. La aplicación envía sus propias cabeceras de seguridad; no hace falta repetirlas en nginx.

Comprobar que responde: `curl -I https://desarrollo2.su-institucion.edu/latam` debe devolver `200`.

## 7. LTI 1.3 con Moodle

Permite entrar desde un curso de Moodle sin otra contraseña y devolver la nota al libro de calificaciones.

### 7.1 En el servidor de Desarrollo2

Con `PUBLIC_BASE_URL` ya definido:

```bash
cd /home/desarrollo2
sudo .venv/bin/python scripts/lti_admin.py clave   # una sola vez: crea la clave privada
sudo chown root:desarrollo2 .lti_private_key.pem
sudo chmod 640 .lti_private_key.pem
sudo .venv/bin/python scripts/lti_admin.py datos   # muestra las direcciones para Moodle
```

Si el proyecto no está en `/home/desarrollo2`, definir `LTI_PRIVATE_KEY_FILE`. **Respaldar la clave aparte**: si se pierde hay que volver a registrar la herramienta en Moodle.

### 7.2 En Moodle (administración)

*Administración del sitio → Extensiones → Módulos de actividad → Herramienta externa → Gestionar herramientas → configurar una herramienta manualmente.*

| Campo de Moodle | Valor |
| --- | --- |
| Nombre de la herramienta | Desarrollo2 |
| URL de la herramienta | `https://desarrollo2.su-institucion.edu/lti/launch` |
| Versión LTI | LTI 1.3 |
| Tipo de clave pública | URL del conjunto de claves (Keyset URL) |
| Conjunto de claves públicas | `https://desarrollo2.su-institucion.edu/lti/jwks` |
| URL de inicio de sesión | `https://desarrollo2.su-institucion.edu/lti/login` |
| URI de redirección | `https://desarrollo2.su-institucion.edu/lti/launch` |
| Contenedor de inicio predeterminado | **Nueva ventana** (la aplicación no se muestra dentro de un marco de otro sitio) |
| Servicios · IMS LTI Assignment and Grade Services | Usar este servicio para sincronizar calificaciones y administrar columnas |
| Privacidad · compartir correo | **Siempre** |
| Privacidad · compartir nombre | Nunca |
| Privacidad · aceptar calificaciones | Siempre |

Guardar y abrir **Ver detalles de configuración**: ahí están el *Platform ID* (dirección del Moodle), el *Client ID* y el *Deployment ID*.

### 7.3 Registrar el Moodle y vincular el curso

```bash
cd /home/desarrollo2
sudo .venv/bin/python scripts/lti_admin.py agregar --nombre "Moodle institucional" \
    --issuer https://moodle.su-institucion.edu --client-id CLIENT_ID --deployment DEPLOYMENT_ID --actividad 1
# Opcional: otro curso de ese Moodle apunta a otra actividad (id del curso en Moodle)
sudo .venv/bin/python scripts/lti_admin.py curso --plataforma 1 --curso 123 --actividad 2
sudo .venv/bin/python scripts/lti_admin.py listar
```

`--actividad` es el número de la actividad de Desarrollo2 (lo informa `crear_actividad.py` y se ve en el selector «Actividad» del panel docente). Los comandos usan las direcciones estándar de Moodle; para otras, ver `--auth-url`, `--token-url` y `--jwks-url`.

### 7.4 Cómo se comporta

- **Estudiantes:** si no tienen cuenta, se crea al entrar, sin contraseña utilizable, y quedan en la actividad del curso. La primera vez leen el aviso de privacidad.
- **Docentes:** necesitan una cuenta habilitada de antemano y permiso en la actividad. Entrar desde Moodle no concede el rol docente.
- **Notas:** al cerrar la evaluación, la nota sobre 10 y la devolución se envían al libro de calificaciones.

Para desactivar una plataforma: `lti_admin.py desactivar --plataforma 1`.

## 8. Respaldos, conservación y actualizaciones

- En `ops/` hay unidades de systemd de respaldo (`desarrollo2-backup.*`) y de revisión de conservación (`desarrollo2-privacy-review.*`). Suponen la carpeta `/home/desarrollo2`; revisar rutas, intérprete de Python y cantidad de copias antes de usarlas, y guardar además una copia fuera del servidor.
- Actualizar: respaldar la base, `git pull`, `pip install -r requirements.txt`, correr las pruebas en una copia sin `.env` y `sudo systemctl restart desarrollo2`.

## 9. Antes de abrir a estudiantes

1. Completar en `.env` los datos de su institución (`INSTITUCION_NOMBRE`, `INSTITUCION_DOMICILIO`, `PRIVACIDAD_CONTACTO_NOMBRE`, `PRIVACIDAD_CONTACTO_CORREO`) y revisar `templates/privacidad.html` según la normativa que corresponda. Si cambian el texto, actualizar `NOTICE_VERSION` en `privacy.py`. Ver [Información para instituciones](PARA_INSTITUCIONES.md).
2. Revisar `templates/privacidad_sitio.html`, las páginas públicas y los textos que nombran a OPEN LAB.
3. Reemplazar la imagen genérica `static/logo-unq-color-rgb-oficial.jpg` por el logo de su institución y ajustar su texto alternativo y enlace en las plantillas.
4. Acordar el tratamiento de datos con el proveedor de IA y con el alojamiento.
5. Decidir de forma expresa si se habilita el análisis de la entrega (`ANALISIS_ENTREGA_IA=1`), el análisis por estudiante (`ANALISIS_POR_ESTUDIANTE=1`) la voz (`VOZ_ACTIVA=1`) y el diseño de actividades (`DISENO_IA=1`) y de criterios (`CRITERIOS_IA=1`) con IA, que no usan datos de estudiantes.
6. Decidir si se activa el trabajo sin conexión (`SIN_CONEXION=1`, apagado por defecto). El archivo que entrega cada estudiante contiene datos personales.
7. Informar a estudiantes y docentes que conversan con una IA y quién la supervisa.

## 10. Problemas frecuentes

| Síntoma | Causa probable |
| --- | --- |
| El servicio no arranca y el registro nombra `FLASK_SECRET_KEY` | Falta la clave en `.env`, o el usuario del servicio no puede leer el archivo |
| Se ingresa y vuelve a la pantalla de ingreso | Se está usando `http`; las cookies exigen `https` |
| No llega el correo con el enlace | Revisar SMTP, STARTTLS, que `PUBLIC_BASE_URL` empiece con `https://` y la carpeta de spam. La cuenta docente debe estar dada de alta |
| El panel docente dice que no hay actividades asignadas | Crear una con `crear_actividad.py` o asignarla con `asignar_docente.py` |
| La IA no responde | Revisar `OPENAI_API_KEY`, el modelo y la salida a internet del servidor |
| El chat no se actualiza solo | El servidor web no está pasando las cabeceras `Upgrade` y `Connection` |

## Voz

La voz (`VOZ_ACTIVA=1`) es opcional y viene apagada. El audio de la voz se envía al proveedor de IA configurado, que tiene que cumplir las normas del país de la institución, o ser una IA local.
