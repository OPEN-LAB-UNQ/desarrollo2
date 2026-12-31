# Voz opcional (dictado y lectura en voz alta)

Estado: **código listo, apagado por defecto**. No cambia nada hasta que la administración active la llave
de la instalación y un docente la habilite en su actividad.

## Qué hace

- **Dictado.** El estudiante toca el micrófono junto a un campo de texto, habla, y el texto aparece en el campo.
  Lo revisa y lo envía como siempre. El navegador graba, el servidor pasa el audio a texto con un proveedor de IA
  (OpenAI, modelo `gpt-4o-mini-transcribe`) y devuelve **solo el texto**.
- **Lectura en voz alta.** Cada respuesta de la IA, del docente o de la clase tiene un botón «Escuchar».
  La voz la pone el navegador (`speechSynthesis`); el texto no sale del dispositivo.

## Llaves (ambas apagadas por defecto)

1. Instalación: `VOZ_ACTIVA=1` en `.env` (lo decide la administración).
2. Actividad: interruptor «Voz» en Administración del panel docente (clave `voz:sesion:<id>` en `configuracion`).
   Solo quien edita la actividad puede cambiarlo.

## Qué NO hace (reglas de diseño)

- **No guarda el audio** (vive en memoria durante el pedido; tope 2 MB y 60 s) ni registra el texto dictado.
  El registro técnico dice solo «Dictado transcripto».
- **No infiere nada de la voz**: ni emociones, ni identidad, ni nivel, ni calidad de expresión. Reconocer emociones
  en el ámbito educativo está prohibido por el art. 5.1.f del Reglamento (UE) 2024/1689, y no tiene sentido pedagógico.
- No hay conversación hablada en tiempo real: es dictado y lectura, por turnos.

## Límites

- 40 dictados por hora por cuenta.
- Formatos admitidos: webm, ogg, mp4, mp3, wav, m4a, aac.
- El micrófono solo se permite en la pantalla del estudiante y solo si la voz está habilitada
  (`Permissions-Policy: microphone=(self)` únicamente en esa respuesta).

## Antes de activarla en producción (pendiente de la administración)

1. ~~**Aviso de privacidad nuevo**~~ **Hecho en la versión 2026-11-21.1** (pendiente de desplegar y de revisión de [RESPONSABLE DEL TRATAMIENTO]): sumar que, con la
   voz habilitada, el audio se envía a un proveedor de IA para pasarlo a texto, que Desarrollo2 no lo guarda, y que el
   proveedor puede conservarlo un tiempo limitado según sus condiciones (verificar la política vigente de OpenAI para
   audio en la API antes de redactar el plazo).
2. **Registro de tratamientos**: agregar «Dictado por voz» con proveedor, finalidad y plazo (sin conservación propia).
3. **Contrato con el proveedor** (el mismo pendiente que para el texto: acuerdo de encargo y transferencias).
4. Con estudiantes de la UE: el audio es un dato personal incluso si se descarta enseguida; evaluar en la EIPD.

## Pruebas

`test_voz.py` (llaves, permisos, límites, formatos, fallas del proveedor y que no se registre contenido).
Probar con micrófono real en cada navegador antes de ofrecerlo: Chrome y Edge (webm/opus), Firefox (ogg/webm)
y Safari (mp4).
