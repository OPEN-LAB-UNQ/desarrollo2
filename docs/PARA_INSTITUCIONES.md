# Información para instituciones

Para quien evalúa instalar Desarrollo2. No es asesoramiento jurídico: cada institución debe validar estos puntos con su normativa.

## Para qué es

Acompañar una actividad en la que el estudiante trabaja un caso, conversa con una IA que pregunta y pide fundamentos, y el docente sigue el recorrido e interviene. Está pensada para educación superior y formación de personas adultas; no se evaluó para menores de edad.

## Para qué no es

- No pone notas: la calificación es del docente.
- No toma decisiones automáticas sobre las personas.
- No hace vigilancia biométrica ni reconoce emociones.
- Los tiempos de respuesta o las señales técnicas no prueban una conducta indebida.

## Qué datos guarda

| Datos | Para qué |
| --- | --- |
| Correo, rol, actividad y contraseña (como hash) | Ingreso y permisos |
| Diálogos, producciones, entregas y reflexiones | Acompañar y evaluar |
| Devoluciones y evaluaciones docentes | Registro académico |
| Fechas, sesiones y datos técnicos | Seguridad y operación |

Se guardan en el servidor de la institución. OPEN LAB no los recibe.

## Qué sale del servidor

Lo necesario para cada función se envía al servicio de IA que la institución configure. Con un proveedor externo, los datos salen hacia él y hay que revisar el contrato. Con un modelo propio (`OPENAI_BASE_URL`, ver la [guía de instalación](INSTALACION.md)), los textos no van a un proveedor externo. Antes del envío se retiran correos y algunos identificadores: es seudonimización, no anonimización.

## Dónde se procesa la IA

La institución elige un proveedor que cumpla las normas de su país, o usa una IA local (`OPENAI_BASE_URL`). El aviso de privacidad muestra a qué servidor se envían los textos cuando se configura uno propio. La aplicación no puede comprobar dónde está alojado: lo verifica la institución.

## Funciones que aumentan el riesgo

De fábrica, nada asiste la evaluación y la voz está apagada.

| Función | Cómo se enciende |
| --- | --- |
| Diseño de consignas (sin datos de estudiantes) | `DISENO_IA=1` |
| Diseño de criterios (sin datos de estudiantes) | `CRITERIOS_IA=1` |
| Análisis de la entrega | `ANALISIS_ENTREGA_IA=1` |
| Análisis por estudiante y juicio docente | `ANALISIS_POR_ESTUDIANTE=1` |
| Voz | `VOZ_ACTIVA=1` |

La administración también puede encenderlas desde la aplicación. Asistir la evaluación puede ser de **alto riesgo** según el Reglamento (UE) 2024/1689 (anexo III, punto 3): quien las enciende asume las obligaciones que correspondan.

Quedan encendidas de fábrica la IA en el debate grupal, la observación sobre la devolución entre pares y «docente como IA», que no califican.

## Transparencia

El estudiante sabe que conversa con una IA, que en algunas actividades el docente puede responder en su lugar y, cuando la corrección se apoyó en IA, lo lee junto a la devolución.

## Conservación y derechos

- Las conversaciones se conservan hasta doce meses después del cierre de la cursada (se cambia con `CONSERVACION_MESES`). La depuración requiere cierre documentado y confirmación: no es automática.
- Queda registro de quién consulta el recorrido individual de cada estudiante (sin el contenido); la administración lo descarga desde el panel. El debate grupal no se registra.
- El docente con permiso puede borrar los registros de un estudiante en una actividad.
- La administración puede descargar desde el panel los datos de un estudiante, para revisarlos y entregarlos. El estudiante no los descarga por sí mismo. Ver [procedimiento de derechos](../ops/PROCEDIMIENTO_DERECHOS.md).

## Lo que todavía no tiene

No tuvo una evaluación de conformidad ni una revisión jurídica para la Unión Europea.

## Qué le toca a la institución

Completar y revisar el aviso de privacidad, elegir el proveedor de IA y firmar lo que corresponda, decidir qué funciones enciende, hacer las evaluaciones de impacto que exija su normativa e informar a estudiantes y docentes.
