# Revisión preliminar de riesgos y acciones

> **Modelo de ejemplo.** Cada institución que instale Desarrollo2 debe completarlo con sus responsables y validarlo. No compromete a los autores del programa.

30/09/2026. Documento de trabajo; NO es una evaluación de impacto concluida,
dictamen jurídico, certificación RGPD ni aceptación institucional del riesgo.

## Prioridades

| Riesgo | Control observado | Próxima medida / quién |
| --- | --- | --- |
| Acceso a cuentas o correo de recuperación | Contraseñas individuales, tokens temporales hasheados, límites y TLS. Credencial SMTP sustituida por una aleatoria exclusiva; entrega de prueba confirmada en Gmail | Maxi: confirmar MFA del buzón y de la cuenta receptora; no se da por activado |
| Acceso excesivo a datos académicos | Autenticación de rol; un docente autorizado en configuración previa | Desarrollo: separar permisos por cursada antes de incorporar más docentes; no compartir cuentas |
| Datos personales dentro de texto enviado a IA | Minimización de identificadores; no garantiza anonimato | Institución/operador: contratos, destinos, minimización por operación y análisis de datos sensibles incidentales |
| Seguimiento interpretado como prueba de fraude | Sin moderador automático (retirado del código el 21/11/2026); evaluación humana | Docente: no inferir deshonestidad por foco/tiempos; justificar necesidad y limitar señales. Verificar cobertura y exactitud antes de usarlas |
| Sugerencia IA condiciona la nota | Sugerencias revisables, cierre docente | Docente: contrastar evidencia, documentar decisión y permitir revisión. La intervención humana debe ser efectiva |
| Conservación incompleta | 39 cierres y reporte diario; ninguna actividad vencida. 85 copias extraordinarias eliminadas con autorización | [RESPONSABLE DEL TRATAMIENTO]: plazos de archivo académico. Operador: revisar tabla auxiliar de seis registros y futuras copias extraordinarias; no borrar sin alcance aprobado |
| Restauración repone datos suprimidos | Restauración aislada de 35 tablas comprobada; procedimiento de conciliación escrito | Operador: no reabrir una restauración sin cotejar supresiones y restricciones; aún no hay una prueba de conciliación de supresiones reales |
| Compromiso del servidor | Servicio con usuario dedicado sin privilegios, código de solo lectura, NoNewPrivileges y aislamiento systemd. Secretos root:desarrollo2 0640, copias 0700 root | Mantener parches, vigilar accesos y comprobar periódicamente recuperación externa; no equivale a pentest ni elimina el riesgo de compromiso de la aplicación |
| Investigación sin consentimiento libre | Proyecto inactivo, exportación bloqueada | Institución: protocolo, libertad frente a relación docente, permisos nominativos y revisión de citas antes de iniciar |
| Incidente no atendido por ausencia | Receptor inicial único confirmado | Institución: circuito institucional de escalamiento y cobertura. Documentación no equivale a guardia activa |

Las prioridades no son un cálculo cuantitativo de riesgo residual. No se concluye
«riesgo bajo» por ausencia de incidentes conocidos. Evitar incorporar datos sensibles
o participantes menores; la audiencia adulta declarada no es verificación de edad.

## Evaluación de impacto: decisión pendiente, con fundamento

Hay seguimiento sistemático de interacciones y asistencia a una evaluación académica
en una relación asimétrica. Esto exige un análisis documentado de necesidad,
proporcionalidad, riesgos y garantías; no basta el aviso. Antes de extender seguimiento,
escalar el uso o activar investigación, la institución debe determinar formalmente si
corresponde EIPD/DPIA bajo la normativa aplicable y realizarla si se exige.

Insumos ya preparados: inventario de datos/destinatarios, controles actuales, plazos
conocidos y pendientes, riesgos y procedimientos. Faltan: base jurídica confirmada,
contexto institucional, contratos y ubicaciones, opinión de responsables/participantes
cuando proceda, evaluación de impacto residual y aprobación de acciones. No registrar
una fecha ficticia de aprobación ni concluir que una lista equivale a DPIA.

[Guía de cumplimiento del EDPB](https://www.edpb.europa.eu/sme/be-compliant/be-compliant_en).

## Resultado técnico de esta revisión

- PostgreSQL: 35 tablas inventariadas solo por esquema y cantidades, sin leer textos
  estudiantiles. 39 cierres registrados; 3 actividades abiertas; ninguna depuración vencida.
- Backups: 29 automáticos; SHA-256 y tamaño coinciden con sus manifiestos. Catálogos
  PostgreSQL legibles. Esto NO prueba una restauración completa ni la integridad de
  todos los adjuntos o una copia externa.
- Fuera de rotación: 85 entradas extraordinarias, aproximadamente 619 MiB en conjunto,
  con 85 archivos de base y 3 archivos de credenciales detectados por nombre. Son copias,
  no necesariamente 85 bases distintas. No se extrajo contenido ni se eliminó nada.
- La carpeta superior de backups tenía modo 0755. El despliegue de este paquete la
  restringe a 0700, registrando el modo anterior para reversión. Los permisos de archivos interiores
  no equivalen por sí solos a exposición pública; importan los directorios padres.
- HTTP HEAD: ingreso, privacidad y acceso por correo 200; rutas de `.env`, backups,
  `ops/PRIVACIDAD.md` y carpeta privada no servidas (404). No es un pentest completo.
- SPF publicado en subdominio; selector DKIM `default` publicado. Sin DMARC específico
  del subdominio; dominio organizativo anuncia `p=none`. No se comprobó alineación real
  en un mensaje entregado ni se modificó DNS.
- Servicio activo, cero reinicios reportados. No hubo cambios de evaluaciones, envíos
  a estudiantes, investigación, purgas ni reinicio de la aplicación por esta revisión.

Informes de metadatos y comprobaciones: almacenamiento restringido separado del código.
La clave de Flask está configurada; no se extrajeron secretos en las salidas.

### Actualización posterior: limpieza autorizada

El 30/09/2026 a las 23:04 UTC (20:04 Argentina), por pedido expreso del usuario, se
eliminaron las 85 entradas extraordinarias antes inventariadas: 362 archivos y
649.436.134 bytes. Se preservaron los 29 respaldos automáticos, se verificó de nuevo
el más reciente y los hashes de los archivos vivos protegidos no cambiaron. No hubo
consultas de escritura a la base, cambios de notas ni reinicio. El servicio sigue activo.
El registro técnico inicial de esta página describe el estado previo a esa limpieza.

Se conserva una copia exclusivamente documental de la operación anterior, sin datos
académicos ni credenciales (`privacy_ops_20260930T230128Z`). El alcance del borrado no
incluye discos, snapshots externos, temporales de otros trabajos ni la tabla auxiliar.
No equivale a borrado forense. La reversión a estados antiguos de las copias eliminadas
ya no está disponible desde ellas; permanece la recuperación con respaldos automáticos.
Acta y plan privados: `/var/lib/desarrollo2-privacy/informes/extraordinary-deletion-*-20260930.json`.

Pruebas: tres tests del nuevo inventario aprobados en local y en el servidor con datos
sintéticos; 84 pruebas de acceso por correo, minimización, privacidad e investigación
ejecutadas en la copia aislada: OK, 21 omitidas por dependencias opcionales PostgreSQL.
Los mensajes de error de SMTP/constancia aparecidos en esa suite corresponden a fallos
simulados. No se enviaron correos reales. No se afirma haber probado un incidente real,
una entrega real de correo o un procedimiento de derechos con una persona afectada.
