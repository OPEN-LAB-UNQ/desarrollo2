# Minimización de datos enviados a IA — 30/09/2026

## Implementado

- Punto único `ai_privacy.private_completion` para todas las solicitudes textuales actuales a OpenAI o compatibles, incluso reparación de respuestas.
- Filtrado local de correos, identificadores conocidos, DNI/CUIT/CUIL/pasaporte numéricos rotulados y teléfonos rotulados. Conserva importes, porcentajes y cifras sin esos rótulos. No detecta todas las firmas, datos sensibles ni identificadores indirectos: NO es anonimización irreversible.
- Se construye un nuevo payload, sin mutar los originales. No se incluyen campos `name`, `user`, `metadata`, `safety_identifier` o `prompt_cache_key`. Contenido no textual falla antes del envío, sin fallback sin filtrar.
- OpenAI recibe `store=false` explícito. No equivale a Zero Data Retention ni suprime registros de abuso. No se envía ese parámetro a otros servidores sin confirmar compatibilidad.
- Chats privados docente/pares excluidos de evaluación preliminar de entrega, análisis individual, sugerencia de devolución y rúbrica. Observaciones libres de validación docente excluidas del análisis individual. La devolución de coevaluación que el propio estudiante solicita validar sigue formando parte de esa función específica.
- Resumen grupal limitado a 200 mensajes recientes del caso Y de la sesión activa; alias locales a la solicitud. No se mezclan cursadas que comparten caso.
- Prompts explicitan que recibir una muestra parcial no prueba falta de aprendizaje; no piden inferir emociones, personalidad, intenciones o fraude.
- Moderador automático retirado del código el 21/11/2026: la aplicación no clasifica el estado emocional ni la conducta del estudiante (Reglamento (UE) 2024/1689, art. 5.1.f). Los registros anteriores que pudieran quedar en base (tipos ALERTA_IA y ALERTA_IA_AUTOMATICA) se muestran neutrales y no como evidencia de conducta/nota. No se borraron ni modificaron evaluaciones.
- Los errores del proveedor no se devuelven literalmente al cliente ni se registran con el contenido del pedido.
- Aviso versionado 2026-09-30.2; se preserva la versión anterior y las constancias ya existentes.

## Seudónimos y claves (fase 1 del encargo de permisos, 07/10/2026)

- La aplicación no arranca sin `FLASK_SECRET_KEY` (salvo `DESARROLLO2_TESTING=1`, solo para pruebas).
  Antes generaba una clave efímera y los seudónimos cambiaban en cada reinicio.
- `SEUDONIMO_SECRETO` (opcional, en `.env`): secreto propio de los seudónimos enviados a la IA y de la
  exportación de investigación. Si no está, se usa `FLASK_SECRET_KEY`, así los seudónimos actuales no cambian.
  **Antes de rotar `FLASK_SECRET_KEY`, copiar su valor actual en `SEUDONIMO_SECRETO`** para conservar la
  continuidad de los seudónimos ya exportados.
- Cálculo centralizado en `seudonimos.py`, con los formatos históricos intactos.

## Pendientes institucionales (no suplidos por código)

Verificar quién contrata la API y la relación real con [RESPONSABLE DEL TRATAMIENTO]; determinar responsable/encargado según funciones efectivas, no asignar a una persona un rol externo por defecto. Formalizar acuerdos pertinentes, transferencias, acceso docente y conservación. La institución debe solicitar y obtener aprobación de ZDR si lo requiere; no consta activado por este cambio. No se firmó ni aceptó ningún contrato desde la aplicación.

Fuentes técnicas: https://developers.openai.com/api/docs/guides/your-data y https://developers.openai.com/api/docs/guides/migrate-to-responses

## Juicio docente (09/10/2026)

El diálogo docente-IA (`juicio_docente.py`) pasa por `private_completion` con el correo del estudiante como identificador a
filtrar, igual que el análisis individual. El contexto se arma en `app._contexto_juicio_docente`: no incluye el chat privado
docente/pares ni alertas automáticas. Los turnos previos del propio diálogo se reenvían (últimos 12) para mantener el hilo.

## La IA señala, no califica (12/10/2026)

- «Sugerir Rúbrica IA» pasó a ser «Evidencias por criterio (IA)». Se le deja de pedir a la IA puntaje por criterio, total,
  nivel global (Bajo/Medio/Alto), devolución al estudiante y justificación de puntajes. Ahora devuelve, por criterio de la
  rúbrica del caso (o los siete por defecto), evidencia a favor y en contra o faltante con cita breve, qué comprobar y los
  límites de lo que vio. El servidor descarta cualquier número, total o nivel que el modelo devuelva igual.
- Resolver esa sugerencia ya no guarda la evaluación docente: solo se marca «revisada» o «descartada».
- La evaluación preliminar de cada entrega ya no pide la etiqueta `calidad_general` (Excelente/Adecuada/Insuficiente); las
  entregas nuevas la guardan vacía y no sale en ninguna respuesta al navegador. La columna se conserva; los valores
  históricos siguen en la base hasta que se decida vaciarlos (`scripts/vaciar_calidad_general.py`, sin `--confirm` solo cuenta).
- Coevaluación: el compañero recibe solo el texto y la fecha de la entrega del otro estudiante, sin su correo ni la etiqueta.
- Coevaluación (12/10/2026, cierre): la IA ya no califica la devolución de un estudiante («Buena/Regular/Pobre») ni la
  bloquea. Solo devuelve una observación que el estudiante puede leer antes de guardar; si la IA no responde, se guarda igual.
- Radiografía del debate grupal: se quitó el nivel de participación («Alta/Media/Baja»). Participantes y cantidad de
  mensajes se cuentan sin IA; la IA solo describe brevemente cómo fue el intercambio. El servidor descarta cualquier otra clave.

## Bibliografía de marco por actividad (16/10/2026)

El docente puede subir textos (PDF, Word, texto) a su actividad. No se guardan los archivos: solo título, autor y el
texto extraído en fragmentos de unos 1.200 caracteres. En cada respuesta de la IA de acompañamiento se suman a la consigna
hasta 3 fragmentos (máx. 3.600 caracteres) elegidos por coincidencia de palabras con el mensaje del estudiante, con la
instrucción de usarlos para orientar y citar, no para resolver la actividad. Pasan por `private_completion` como el resto.
Los estudiantes ven título y autor; no descargan ni leen el texto. El docente es responsable de tener derecho a usar el material.
- Aviso y detección de datos sensibles (21/11/2026): en el chat con la IA y en el debate grupal, un mensaje con una tarjeta o cuenta bancaria, una contraseña o clave, un número de documento o una declaración de salud en primera persona no se envía a la IA ni se guarda; se le avisa a la persona sin repetir lo escrito. En el chat con el docente no se bloquea (lo lee una persona y no va a la IA), solo se avisa. Es una detección por reglas (`datos_sensibles.py`, con pruebas): reduce el riesgo, no lo elimina, y tiene falsos positivos y negativos. No clasifica identidad, orientación, discapacidad ni emociones.
