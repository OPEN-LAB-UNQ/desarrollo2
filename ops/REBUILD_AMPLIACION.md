# Rebuild: ampliación del 30 de septiembre de 2026

## Alcance

- Tres consignas existentes y cuarta pregunta de control opcional, elegida por el docente.
- Intentos históricos conservan sus propias preguntas y respuestas. Los nuevos también.
- Guía cualitativa: recorrido, decisión y perturbación. No se suman puntajes.
- Trayectoria de posición, escrita por el docente como parte de la devolución visible al estudiante.
- Apoyo local de lectura: coincidencias léxicas en mensajes del estudiante con IA, fragmento y vínculo al contexto. Máximo dos por tipo de señal; no detecta pensamiento, no ordena estudiantes y no sustituye el historial completo.
- Las preguntas sugeridas se copian manualmente, después de revisión. No se envían ni cambian consignas automáticamente. Para una perturbación verdaderamente situada, el docente debe adaptar el borrador al argumento concreto.
- Reconocimiento ciego: solo protocolo orientativo. No hay generación de señuelos ni recolección experimental activa.

## Compatibilidad y privacidad

No hay cambios de esquema. La cuarta consigna usa el JSON de configuración e intentos ya existente; la trayectoria forma parte del texto de devolución ya existente. No se cambian notas, asignaciones, entregas ni la configuración de actividades en producción.

Las sugerencias no llaman proveedores externos. Se mantiene el alcance de conservación de evidencias Rebuild del aviso vigente. No se crean consentimientos experimentales ni se reutilizan mensajes para otros fines.

La identificación docente sigue siendo la actual: esta ampliación no resuelve el acceso compartido ni implementa autorización por curso. Son pendientes de seguridad separados.

## Validación y reversión

Pruebas con SQLite en memoria y PostgreSQL temporal, más carga completa en una aplicación aislada. El despliegue valida huellas de los cuatro archivos reemplazados y guarda una copia recuperable. Un rollback restaura esos archivos y retira los archivos nuevos; los JSON de cuatro consignas exigen conservar el lector ampliado si hubiera nuevos intentos antes de revertir. No revertir a la interfaz de tres consignas después de recibir intentos de cuatro sin adaptar primero su lectura.
