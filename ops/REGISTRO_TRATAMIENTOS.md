# Inventario de tratamientos y destinatarios

> **Modelo de ejemplo.** Cada institución que instale Desarrollo2 debe completarlo con sus responsables y validarlo. No compromete a los autores del programa.

Fecha: 30/09/2026. Versión preparatoria para validación institucional.
UNQ: responsable indicado por coordinación, no formalmente confirmado en esta revisión.
[responsable designado por la institución]: referente operativo, no DPO designado ni encargado contractual
acreditado. Finalidad principal: enseñanza y evaluación formativa de personas adultas.
La base jurídica concreta de cada tratamiento debe ser aprobada/documentada por la
institución; leer el aviso NO equivale a consentir todo tratamiento.

## Tratamientos

| Operación | Datos / soporte | Acceso y finalidad | Conservación / pendiente |
| --- | --- | --- | --- |
| Cuentas y acceso | Correo, rol, hash de contraseña, sesiones y tokens hasheados; `auth_*` | Persona titular y operador; autenticar y evitar abusos | Enlace 20 min, sesión 12 h según implementación; limpieza por flujos. Política de baja de cuentas pendiente |
| Actividad pedagógica | `mensajes`, `estado_alumnos`, `alumnos_visibilidad`, actividad, producción inicial, conversación docente/IA | Docente responsable; acompañamiento y organización | Mensajes/borrador inicial: 12 meses tras cierre documentado; no incluye automáticamente toda evidencia académica |
| Entregas y evaluación | `entregas_finales`, `evaluaciones_docentes`, coevaluación, autoría, validaciones, comprobaciones y evidencias | Alumno y docente según funciones; valoración y revisión | Plazo de archivo académico pendiente UNQ; excluidos del purgado vigente |
| Sugerencias IA | `sugerencias_evaluacion_ia` (desde 12/10/2026: evidencias por criterio; los registros anteriores de propuestas de puntaje se conservan, la aplicación ya no las genera), campos de sugerencia y análisis grupal | Apoyo a revisión humana. No hay calificación ni etiqueta automática: resolver una sugerencia no guarda la evaluación y `entregas_finales.calidad_general` ya no se completa; las 210 etiquetas históricas se vaciaron el 12/10/2026 (volcado previo solo para root en `/root/backups-desarrollo2/`, a borrar el 11/11/2026). La coevaluación y el análisis grupal tampoco califican: la IA solo observa o describe | Análisis grupal incluido en purgado de cursada; sugerencias y evaluación requieren plazo específico |
| Seguimiento | `eventos_pedagogicos`, marcas temporales y metadatos de interacción | Contextualizar proceso, no prueba automática de fraude | Eventos incluidos en purgado; evaluar necesidad/proporcionalidad de cada señal |
| Rebuild | Configuración, preguntas, respuestas, devoluciones; con una IA nueva, conversación y marcas (se envían a la IA configurada el caso, las consignas y esa conversación) | Actividad pedagógica y revisión docente | Tablas vacías al revisar; plazo institucional pendiente, no purgado automático |
| Opiniones piloto | `feedback_piloto` (incluye texto libre) | Mejorar herramienta; no convertir en datos de investigación sin encuadre | Plazo/finalidad detallada pendientes |
| Cumplimiento | Avisos versionados, constancias de lectura, cierres, auditoría de purgas y futuros expedientes | Acreditar información y actuaciones | Plazos específicos pendientes; registros separados y mínimos |
| Infraestructura | Logs, límites por cuenta/IP, respaldos, correo de acceso y soporte | Seguridad, continuidad y atención | Un respaldo automático verificado; reemplazo tras nueva generación diaria exitosa. Logs/correo/copias extraordinarias requieren política explícita |
| Investigación futura | Textos y fragmentos, solo registros futuros elegibles | Equipo de [RESPONSABLE DEL TRATAMIENTO] autorizado nominativamente | NO iniciada, exportación bloqueada; decisiones separadas y 12 meses para copias de trabajo, según borrador |

La revisión de esquema encontró además `cleanup_coevaluaciones_duplicadas` con seis
filas históricas y campos de mensaje/identificador: copia auxiliar a incluir en revisión
de retención y solicitudes, no cubierta por el purgado normal. No se leyó ni eliminó
su contenido. `archivos_contexto`, declaraciones, observaciones y metadatos pueden
contener datos personales aunque el nombre del campo no lo indique.

## Destinatarios y proveedores a formalizar

| Servicio | Datos potenciales | Verificación técnica / documentación pendiente |
| --- | --- | --- |
| Alojamiento VPS y administración | Base, archivos, logs, backups, secretos | Identificar razón social, país de almacenamiento, administradores, subencargados y acuerdo; dirección IP no prueba jurisdicción |
| Proveedor IA OpenAI | Consignas, mensajes y material mínimo de evaluación según operación | Filtro local de identificadores y `store=False`; no demuestra anonimato, retención cero ni contrato aceptado. Revisar cuenta, contrato, transferencias y configuración efectiva |
| Correo SMTP de acceso | Destinatario y enlace temporal a solicitud | TLS/autenticación comprobados antes; entrega real y firma/alineación no verificadas. Revisar proveedor, logs, contrato y retención |
| Buzón operativo Gmail | Solicitudes e incidentes recibidos, respuestas | Evitar textos académicos innecesarios; MFA, acceso, retención y encuadre institucional no comprobados |
| Equipo docente / instituciones participantes | Datos de sus actividades | Formalizar competencias y acceso por cursada. No confundir visita/demostración con cesión autorizada |
| Investigación de [RESPONSABLE DEL TRATAMIENTO] | Solo lo autorizado en futuro protocolo | Nómina, confidencialidad y permisos separados antes de comenzar; no acceso actual por esta finalidad |

No se verificaron acuerdos firmados ni ubicación efectiva de cada proveedor. Un enlace
de presentación a otra web no es equivalente a integrar un rastreador; revisar ambas
situaciones por separado. Las transferencias requieren análisis según las jurisdicciones
aplicables, no solamente porque algún visitante ingrese desde Europa.

## Inventario técnico reproducible

`scripts/privacy_inventory.py` consulta PostgreSQL en transacción de solo lectura:
tablas, columnas y cantidades; registra tamaños y permisos de copias sin extraer textos,
nombres o correos de alumnos. No importa `app.py`/`db.py`, no ejecuta migraciones ni
elimina archivos. Evita seguir enlaces simbólicos en el inventario de backups.

Ejecución por operador autorizado: `python3 scripts/privacy_inventory.py`.
La salida es interna; guardarla con permisos 0600 bajo un directorio 0700. No incluir
el inventario, expedientes, `.env` ni backups en paquetes públicos de código abierto.
No reemplaza un registro institucional aprobado ni una evaluación de impacto.

## Control de acceso docente (07/10/2026)

| Operación | Datos / soporte | Acceso y finalidad | Conservación / pendiente |
| --- | --- | --- | --- |
| Permisos docente-actividad | `docentes_actividades` (cuenta docente, actividad, permiso, fecha, quién asignó), `auth_administradores` | Limitar la consulta y edición de registros pedagógicos a los docentes responsables o codocentes de cada actividad; administradores para operación | Vive mientras exista la actividad; cambios registrados en `eventos_pedagogicos` (`DOCENTES_ACTIVIDAD`, `CASO_GUARDADO`, `CASO_ARCHIVADO`) |

Efecto sobre los tratamientos ya inventariados: la fila "Actividad pedagógica", "Entregas y evaluación", "Sugerencias IA",
"Seguimiento" y "Rebuild" pasan de "docente responsable" (acceso de cualquier cuenta docente) a "docentes asignados a la
actividad". Las notificaciones en tiempo real dejan de llegar a todas las cuentas docentes conectadas.

## Consultas institucionales (09/10/2026)

| Operación | Datos / soporte | Acceso y finalidad | Conservación / pendiente |
| --- | --- | --- | --- |
| Formulario de contacto de `/presentacion` | `contactos_institucionales` (nombre, institución, correo, mensaje, fecha, origen, estado); copia por correo al buzón `CONTACTO_DESTINO` con `Reply-To` de quien consulta | Administradores (`/docente/contactos`); responder consultas de instituciones y contar el interés generado por la difusión | Datos de personas adultas que consultan por iniciativa propia; aviso breve en el formulario. Sin plazo definido todavía: proponer borrar o anonimizar a los 12 meses de respondida. Límite 5 envíos por hora y 40 por día por IP; campo trampa para bots |

## Juicio docente (09/10/2026)

| Operación | Datos / soporte | Acceso y finalidad | Conservación / pendiente |
| --- | --- | --- | --- |
| Diálogo docente-IA sobre un recorrido | `juicio_docente_dialogos` (estudiante, actividad, docente, turnos docente/IA, fecha). A la IA se envía lo mismo que al análisis individual: caso, rúbrica, evidencias EDID, muestra del diálogo (30 mensajes), entrega y estado de la evaluación, con seudónimo y filtro de identificadores (`private_completion`, `store=false`) | Docentes con permiso de edición sobre la actividad; examinar evidencias y fundamentar la devolución. No produce nota ni decisión automática | No incluido todavía en el purgado de cursada: evaluar si sigue el plazo de los mensajes (12 meses tras cierre) o el de la evaluación docente. Borrado manual por el docente ("Empezar de nuevo") |

## Coevaluación: acceso del compañero asignado (12/10/2026)

| Operación | Datos / soporte | Acceso y finalidad | Conservación / pendiente |
| --- | --- | --- | --- |
| Lectura del recorrido por el par asignado | `/api/alumno/charla_asignada`: diálogo con la IA, chat con el docente y devoluciones de pares de la actividad (`get_historial`), y de la entrega final solo el texto y la fecha (sin correo ni etiqueta) | Estudiante asignado por el docente como revisor; elaborar la devolución. En pantalla el evaluado aparece con alias, pero el contenido puede permitir reconocerlo. Desde el 27/12/2026 el compañero no ve el chat con el docente | Sin copia propia: lee los registros de la actividad, que siguen sus plazos. Informado en el aviso `2026-10-12.2` (apartado 4), en la guía del estudiante y en el panel docente; la interfaz ya no lo llama «privado» |

## Invitación a una actividad por enlace (16/10/2026)

| Operación | Datos / soporte | Acceso y finalidad | Conservación / pendiente |
| --- | --- | --- | --- |
| Código pendiente de un estudiante invitado | `codigos_acceso_pendientes` (correo, código de actividad, fecha), cargado desde `/unirse/<código>` → `/cuenta/acceso` | Asignar al estudiante a la actividad del enlace en su primer ingreso, aunque abra el correo en otro dispositivo | Se borra al primer ingreso; si no ingresa, se ignora pasados 30 días (limpieza física pendiente de sumar al purgado) |

## Bibliografía de marco (16/10/2026)

| Operación | Datos / soporte | Acceso y finalidad | Conservación / pendiente |
| --- | --- | --- | --- |
| Textos de referencia de una actividad | `bibliografia_documentos` (título, autor, nombre de archivo, tipo, tamaño, correo de quien subió, fecha) y `bibliografia_fragmentos` (texto extraído). No contiene datos de estudiantes; no se guarda el archivo original | Docentes con permiso de editar la actividad suben y quitan; la IA usa fragmentos pertinentes; estudiantes ven título y autor | Hasta que el docente los quite. Pendiente: incluirlos en el cierre/purgado de la actividad |

## Ingreso desde el aula virtual con LTI 1.3 (17/10/2026)

| Operación | Datos / soporte | Acceso y finalidad | Conservación / pendiente |
| --- | --- | --- | --- |
| Ingreso desde Moodle u otra aula virtual registrada | Del aula virtual se recibe el correo (para la cuenta), el identificador opaco `sub`, el rol y el curso. No se guardan nombre ni otros datos. `lti_platforms`, `lti_contexts`, `lti_links` (correo, `sub`, curso, actividad, dirección de calificación), `lti_states` (vence a los 10 min) | Solo plataformas registradas a mano (`scripts/lti_admin.py`). Estudiantes: cuenta sin contraseña utilizable y alta en la actividad vinculada al curso. Docentes: solo si ya tienen cuenta y permiso en esa actividad. Antes de usar la aplicación se pide la constancia de lectura del aviso | Mientras dure la vinculación. Pendiente antes de activar con una institución: sumar al aviso de privacidad (nueva versión) que los datos pueden venir del aula virtual y que la nota vuelve a ella; incluir las tablas `lti_*` en el purgado |
| Devolución de la nota al libro de calificaciones | Al cerrar una evaluación, la nota sobre 10 y la devolución se envían al aula virtual (LTI AGS). `lti_scores` registra fecha, nota y resultado | Solo para estudiantes que entraron por LTI y si el aula virtual habilitó la publicación de notas | `lti_scores`: pendiente definir el plazo junto con el resto de los registros de evaluación |
