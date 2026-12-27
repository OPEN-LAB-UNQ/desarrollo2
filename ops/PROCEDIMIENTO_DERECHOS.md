# Atención de derechos — Desarrollo2

> **Modelo de ejemplo.** Cada institución que instale Desarrollo2 debe completarlo con sus responsables y validarlo. No compromete a los autores del programa.

Versión operativa preparada el 30/09/2026. Responsable de ejecución: [responsable designado por la institución]. Canal: [correo de contacto].
Pendiente de validación institucional/jurídica; no acredita cumplimiento integral.
Institución indicada como responsable por la coordinación, aún pendiente de formalización.

## Recepción y registro

1. Revisar el buzón cada día hábil. Registrar el pedido al recibirlo, aunque sea
   informal; no exigir fórmulas jurídicas. Asignar identificador `DER-año-correlativo`.
2. Acusar recibo manualmente. Objetivo interno propuesto: siguiente día hábil,
   sin sustituir ni extender el plazo legal. No existe envío automático.
3. Verificar identidad de manera proporcional mediante la cuenta y un canal
   comprobado. Conocer un correo o recibir un mensaje que lo menciona no basta.
   Ante dudas usar una comprobación adicional mínima; no pedir DNI por rutina
   ni enviar contraseñas. Registrar el método, no copias innecesarias de documentos.
4. Anotar qué pide y qué actividades alcanza; consultar dudas concretas sin
   exigir que el estudiante conozca tablas, nombres técnicos o todos sus registros.

El registro de casos irá en almacenamiento restringido, nunca en `static/`, Git,
una presentación pública ni un ZIP compartido. Cada expediente contiene: ID,
fecha y zona de recepción, referencia privada al solicitante, identidad verificada,
tipo de pedido, normativa/plazo aplicable, acciones, decisión/fundamento, responsable,
fecha de respuesta, canal seguro, seguimiento de copias y cierre. Separar el índice
sin nombres del contenido identificable. El plazo de estos expedientes requiere
definición institucional; no conservarlos indefinidamente por defecto.

## Plazos a comprobar al abrir el expediente

- Argentina: acceso, diez días corridos desde la intimación fehaciente; rectificación,
  actualización o supresión, máximo cinco días hábiles desde el reclamo o advertencia
  del error (arts. 14 y 16, Ley 25.326). No esperar a una formalidad para comenzar.
- Si resulta aplicable el RGPD: responder sin demora indebida y dentro de un mes.
  La eventual extensión por complejidad debe justificarse e informarse dentro del
  primer mes; no es automática. No sustituir los plazos argentinos por este plazo.
- Determinar con la institución las reglas aplicables a actividades en Colombia.
  No presumir que Argentina/RGPD cubren todos los casos.

## Resolución

**Acceso:** localizar cuenta, actividad, conversaciones, entregas, evaluaciones,
Rebuild, eventos, avisos aceptados, sugerencias de IA, feedback y copias auxiliares.
El exportador interno `scripts/privacy_export.py` prepara registros por identificador
exacto en `/var/lib/desarrollo2-privacy/expedientes`, con directorios 0700 y archivos
0600. Requiere operador administrador, referencia `DER-año-código` y comprobación
previa de identidad (`--identity-verified`). El correo se introduce por entrada
estándar, no como argumento visible del proceso. No modifica la base ni envía correos.
Excluye hashes de contraseñas y tokens. Las coevaluaciones y los textos libres pueden
contener información de terceros: el resultado es un BORRADOR INTERNO, no una copia
lista para entregar. Revisar alias históricos, adjuntos, logs y proveedores por separado.
Revisar el borrador en siete días y eliminarlo cuando deje de ser necesario, registrando
la actuación; este objetivo operativo no cambia el plazo legal de respuesta ni activa
un borrado automático del expediente.
Preparar una copia comprensible y explicar finalidades, destinatarios y conservación.
Revisar manualmente información de compañeros/docentes/terceros; no enviar un volcado
completo de la base ni hashes de contraseñas, tokens o credenciales. Entregar por canal
verificado con acceso restringido. No enviar historiales abiertos por correo ordinario.

**Rectificación:** comprobar y corregir el dato inexacto en los lugares afectados,
dejar trazabilidad mínima y revisar comunicaciones a destinatarios. Una disconformidad
con una nota exige revisión docente; no alterar calificaciones sin esa revisión.

**Supresión/limitación/oposición:** determinar alcance y fundamento. No borrar en bloque
la cuenta con sus notas. Distinguir datos innecesarios de archivos con obligación de
conservación acreditada; responder también si hay una limitación o negativa fundada,
indicando vías de reclamo. Considerar bloqueo cuando corresponda durante la comprobación.
Aplicar una operación revisada y respaldada, nunca SQL improvisado. El purgado por
cursada de `privacy_retention.py` NO resuelve automáticamente una solicitud individual.

**Copias/proveedores:** localizar exportaciones, registros auxiliares, backups y
destinatarios. Documentar acciones posibles y pendientes. Se conserva solo el último
respaldo automático verificado, con generación diaria y sustitución tras éxito; si
falla la generación, se mantiene el anterior. Las extraordinarias tienen control
separado. Al restaurar, reaplicar supresiones/restricciones
antes de reabrir el servicio. No prometer que se borró de todos los lugares sin verificar.

**Investigación:** sigue sin ejecutarse; no hay consentimientos operativos ni copias
de estudio autorizadas. Un pedido relativo a material histórico no habilita usarlo
para investigar. Si existen exportaciones anteriores, localizarlas y evaluarlas.

Cerrar solamente después de responder y comprobar lo ejecutado. Mantener tareas
residuales explícitas y escalar a la institución conflictos de conservación o competencia.

## Plantilla breve de acuse (envío manual)

«Recibí tu solicitud sobre tus datos en Desarrollo2. La registré con referencia [ID].
Voy a verificar su alcance y, si hace falta, te pediré únicamente la información
necesaria para confirmar tu identidad. Te responderé por este canal verificado dentro
del plazo aplicable. No necesitás enviar tu contraseña ni datos de otras personas.»

## Referencias

- [Ley argentina 25.326](https://www.argentina.gob.ar/normativa/nacional/ley-25326-64790/texto), arts. 14–16.
- [EDPB: derechos de las personas](https://www.edpb.europa.eu/sme/be-compliant/respect-individuals-rights_en).

La recepción y resolución requieren actuación humana. Este documento no crea un
servicio de guardia, automatización de plazos ni una delegación institucional firmada.
