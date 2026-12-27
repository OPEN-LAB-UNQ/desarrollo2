# Incidentes de datos — Desarrollo2

> **Modelo de ejemplo.** Cada institución que instale Desarrollo2 debe completarlo con sus responsables y validarlo. No compromete a los autores del programa.

Preparado el 30/09/2026. Receptor inicial único: [responsable designado por la institución],
[correo de contacto]. Sin notificaciones automáticas ni designación de DPO.
Pendiente de validación institucional y definición de un reemplazo autorizado para ausencias.

## Qué registrar y hacer

1. Abrir expediente `INC-año-correlativo` al detectar pérdida, alteración, acceso
   indebido, indisponibilidad relevante o exposición de datos. Registrar por separado
   momento de ocurrencia conocido, detección y conocimiento efectivo, con zona horaria.
2. Registrar sistemas, categorías y cantidades aproximadas de afectados/registros,
   fuente del aviso, hechos comprobados e incertidumbres. No copiar chats completos,
   contraseñas ni tokens al correo o al registro general.
3. Contener de forma proporcional: aislar el componente afectado, revocar accesos o
   enlaces comprometidos y rotar secretos si corresponde, coordinando la intervención.
   No borrar evidencia ni ejecutar una restauración que reponga accesos indebidos.
   Preservar logs pertinentes con hash, origen, fecha, custodio y acceso restringido.
4. Analizar confidencialidad, integridad y disponibilidad: identidad revelada, textos
   sensibles, contexto académico, discriminación, notas, posibilidad de reidentificar,
   cantidad, duración y si los datos se recuperaron o pudieron copiarse. No declarar
   riesgo bajo solo por usar seudónimos o porque no hay reclamos.
5. Informar al responsable institucional sin demora y decidir las comunicaciones
   correspondientes. Ser receptor inicial único NO exime de otras notificaciones.

## Decisión de comunicación

Si aplica RGPD: el encargado informa al responsable sin demora indebida. El responsable
notifica a la autoridad competente sin demora y, cuando sea posible, dentro de 72 horas
de tener conocimiento, salvo que sea improbable un riesgo para las personas. Si hay alto
riesgo, comunicar también a las personas sin demora indebida, considerando las excepciones
legales. Si falta información, no esperar una investigación perfecta: valorar comunicación
inicial y ampliaciones. Justificar retrasos. Documentar incluso decisiones de no notificar.

Las 72 horas NO se presentan como regla universal argentina. Verificar obligaciones
argentinas, colombianas, sectoriales, institucionales y contractuales según cada incidente.
Si hay duda, escalar temprano a asesoría institucional; no esperar que venza el plazo.

El registro debe contener: decisión, fundamento, normativa, destinatarios, plazos,
contenido mínimo, quién autoriza, fecha de envío y constancia de recepción cuando exista.
Para afectados: lenguaje claro, qué ocurrió, posibles consecuencias, medidas y canal
de contacto; no identificar a otros alumnos. Nunca asegurar ausencia de daño sin evidencia.

## Recuperación y cierre

- Corregir la causa y probar con datos sintéticos antes de reabrir cuando sea posible.
- Verificar integridad y privilegios. En restauraciones, conciliar el registro de
  supresiones/restricciones actual para no reintroducir datos eliminados legítimamente.
- Documentar acciones pendientes, seguimiento y lecciones. Preservar solo evidencia
  necesaria, con plazo institucional por definir y restricciones de acceso.
- Un simulacro de escritorio no acredita una restauración real ni una respuesta efectiva
  a una filtración. Mantener separadas esas pruebas.

## Plantilla de expediente (campos, sin datos reales)

ID / receptor / detección / conocimiento / descripción / sistemas / categorías /
cantidades estimadas / evidencia restringida / contención / análisis de riesgo /
decisiones de comunicación y fundamentos / responsable institucional contactado /
acciones correctivas / comprobaciones / cierre / revisión posterior.

## Fuente y alcance

[EDPB: gestión de brechas](https://www.edpb.europa.eu/sme/assess-the-risks/data-breaches_en).
Es una guía operativa, no una evaluación jurídica individual ni un sistema de alerta
automática. Falta formalizar el circuito de escalamiento con la institución y probarlo con ella.
