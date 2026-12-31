# Investigación prevista en Desarrollo2 — borrador operativo

> **Modelo de ejemplo.** Cada institución que instale Desarrollo2 debe completarlo con sus responsables y validarlo. No compromete a los autores del programa.

Estado confirmado por la coordinación el 30/09/2026: proyecto aún no ejecutado.
No acredita aprobación institucional, ética, base jurídica validada ni consentimiento.

## Decisiones confirmadas

- Participantes mayores de 18 años.
- Objetivo: estudiar cómo construyen y revisan su razonamiento con IA y cómo el docente
  acompaña y evalúa el proceso.
- Personas con acceso futuro: integrantes autorizados del equipo de [RESPONSABLE DEL TRATAMIENTO], bajo
  confidencialidad. Antes de iniciar debe existir una nómina y permisos nominativos.
- Se prevé analizar textos, no únicamente estadísticas.
- Excluir registros históricos: no crear autorizaciones retroactivas ni incluirlos por
  haber leído el aviso pedagógico. No borrar por este motivo los originales académicos.
- Dos decisiones separadas, sin selección predeterminada: análisis; y publicación de
  fragmentos desidentificados. La segunda no es condición para la primera.
- No debe haber consecuencias sobre acceso, enseñanza, trato o nota por negarse/retirarse.
- Revisar citas individualmente y descartar las que permitan identificar al participante.
- Copias de trabajo: máximo doce meses desde el cierre documentado de la cursada.
  Al término, solo resultados realmente anónimos y publicaciones autorizadas. No aplicar
  ese plazo indiscriminadamente a notas o archivos académicos sujetos a otra norma.
- Referente operativo único: [responsable designado por la institución];
  [correo de contacto]. Sin avisos externos automáticos ni designación de DPO.

## Implementación actual, expresamente desactivada

La vista `/docente/investigacion/borrador` requiere una cuenta docente autenticada.
Solo ofrece información y casillas desactivadas; no existe formulario POST, captación de
consentimientos, invitación estudiantil, envío de correos o migración de datos de estudio.
La ruta histórica `/docente/exportar_investigacion.csv` devuelve 409 para docentes y no
ejecuta consultas ni genera CSV. Otros registros pedagógicos y devoluciones no cambian.
No usar las vistas o exportaciones docentes para eludir esta separación de finalidades.
La suspensión no recupera exportaciones que hubieran sido descargadas previamente.

No hay un flag que habilite accidentalmente la investigación. Activarla requiere un
cambio explícito y pruebas. La pantalla preparada NO es un mecanismo operativo de
consentimiento ni una autorización para iniciar el estudio.

## Condiciones previas de inicio

1. Revisar y confirmar protocolo, actividades, población, fechas, encuadre institucional
   y base jurídica. Determinar revisión ética/evaluación de impacto según corresponda.
2. Validar libertad real para decidir dada la relación docente-estudiante; limitar el
   acceso a las decisiones durante la calificación y considerar separar funciones.
3. Implementar registro versionado de información y decisiones por estudio/actividad,
   con fecha de aceptación y retirada, evidencia mínima y plazo de conservación propio.
4. Filtrar registros nuevos posteriores a la aceptación válida. Una modificación posterior
   de un texto antiguo no debe convertir todo su historial en material elegible.
5. Desactivar uso futuro al retirar; localizar y suprimir copias identificables de trabajo
   cuando corresponda. Explicar límites frente a resultados anónimos y publicaciones
   difundidas. No prometer retirar copias de terceros que no puedan controlarse.
6. Crear un espacio de investigación separado, nómina de acceso, auditoría de exportaciones,
   revisión humana de citas y proceso de eliminación de copias al vencer los plazos.
7. No incorporar otros proveedores, reutilización para modelos de IA, transferencias o
   finalidades adicionales sin evaluación e información específica.

## Riesgos preliminares que requieren evaluación

- Coacción o percepción de consecuencias académicas al consentir ante quien califica.
- Reidentificación por citas, contexto, grupos pequeños o combinación de métricas.
- Mezcla de registros anteriores/no consentidos con producciones nuevas.
- Copias y publicaciones difíciles de retirar; persistencia en respaldos o dispositivos.
- Acceso docente general no equivale a autorización para investigar.

Estas notas no son una evaluación de impacto concluida ni un registro institucional
aprobado. El borrador debe revisarse antes de presentarlo a estudiantes.
