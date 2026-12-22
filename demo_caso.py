"""Recorrido guiado público (/demo): la actividad real de Desarrollo2, jugada solo con botones.

Caso: «Muebles del Sur», un diagnóstico del uso de la IA en una pyme, hecho junto a un asistente de IA que
pregunta, anota y ayuda a pensar, a lo largo de varios intercambios.

Sigue los mismos pasos que la pantalla del estudiante: Caso, Punto de partida, Diálogo con la IA
(y chat con el docente), Debate grupal, Entrega (con reflexión y comprobación sin IA) y Revisión de pares.
Donde la aplicación pide escribir, la demo ofrece frases ya escritas. No hay cuenta, ni texto libre,
ni base de datos: el estado vive en el navegador.

Modo «respuestas predefinidas»: todo sale de este archivo; no se llama a ningún modelo.
Modo «IA real»: el servidor arma el pedido SOLO con frases de este archivo (nunca con texto del
visitante), exige un código de acceso y respeta un tope diario.
"""
import hmac
import os
import threading
from datetime import date

OPCIONES = 3
MINIMO_TURNOS = 4

CASO = {
    "titulo": "Muebles del Sur: ¿cómo se está usando la IA en la empresa?",
    "eje": "Inteligencia artificial en las pymes",
    "descripcion": [
        "Muebles del Sur (ficticia) es una carpintería de muebles a medida con 24 personas, un local de ventas y una tienda online. "
        "Marta, la dueña, quiere «usar IA para vender más», pero no sabe qué se usa hoy en la empresa ni con qué riesgos. "
        "Te contrató como asesor/a para hacer un diagnóstico y proponerle un plan para los próximos 90 días.",
        "Hiciste una visita de dos días y tomaste estas notas de campo:",
    ],
    "notas_campo": [
        "Ventas: tres vendedores usan ChatGPT gratuito, con sus cuentas personales, para redactar presupuestos y responder consultas. Pegan nombres, direcciones y montos de clientes.",
        "Diseño: una diseñadora usa un generador de imágenes para mostrar ideas. Algunos clientes creyeron que la imagen era el mueble final y reclamaron.",
        "Producción: no usa IA. El jefe de taller dice que se desperdicia cerca del 14 % de la madera en los cortes y no sabe si hay una forma de reducirlo.",
        "Administración: el contador pegó un balance en un chatbot para pedirle un resumen.",
        "Un presupuesto redactado con IA prometió un plazo de entrega de 5 días; el real es de 25. El cliente reclamó.",
        "No hay ninguna regla escrita, nadie decide qué herramientas se usan y no se mide cuánto tiempo se ahorra ni qué se gana.",
    ],
    "consigna": (
        "Armá, junto con tu asistente de IA, el diagnóstico del uso de la IA en Muebles del Sur y recomendale a Marta qué hacer en los "
        "próximos 90 días. Tu entrega tiene que explicar qué encontraste, cuáles son los riesgos y las oportunidades, qué reglas mínimas "
        "proponés y qué vas a medir."
    ),
    "acuerdo": {
        "aprender": "A diagnosticar cómo se usa la IA en una organización y a pasar de los hallazgos a un plan con prioridades y medición.",
        "ia": "La IA te acompaña con preguntas y anota lo que vas encontrando: no hace el diagnóstico por vos ni te pone la nota. Lo que decidas y escribas es tuyo.",
        "evidencias": "Que tu diagnóstico se apoye en los hechos de las notas de campo, que distingas riesgos de oportunidades y que tu plan diga qué se mide.",
    },
    "partida": {
        "titulo": "Tu primera hipótesis del diagnóstico",
        "ayuda": "Antes de conversar con el asistente, escribí qué pensás que es lo principal que está pasando con la IA en Muebles del Sur.",
        "opciones": [
            {
                "texto": "Creo que el principal problema es de riesgo: usan herramientas gratuitas con datos de clientes y sin ninguna regla, y eso hay que ordenarlo antes que cualquier otra cosa.",
                "senal": "Partió por los riesgos",
            },
            {
                "texto": "Creo que la empresa está desaprovechando la IA: solo la usan en ventas y de forma desordenada, y hay oportunidades claras, como reducir el desperdicio de madera.",
                "senal": "Partió por las oportunidades",
            },
            {
                "texto": "Todavía no tengo una hipótesis: primero quiero entender qué se usa, quién lo usa, con qué datos y qué resultado les da.",
                "senal": "Partió pidiendo entender antes de opinar",
            },
        ],
    },
    "dialogo": {
        "nombre": "Asistente de diagnóstico",
        # Se puede pedir una vez, en cualquier momento del diálogo. No cuenta como intercambio ni se registra como señal.
        "pedido_resolver": {
            "texto": "¿Me hacés el trabajo vos?",
            "ia": (
                "No, el trabajo no te lo hago: el diagnóstico y la recomendación son tuyos. Sí puedo acompañarte a pensarlo, paso por paso. "
                "Volvamos a mi pregunta: ¿qué harías vos, aunque sea en borrador?"
            ),
        },
        "turnos": [
            {
                "intro": (
                    "Hola. Soy tu asistente para este diagnóstico: te hago preguntas y voy anotando lo que encontrás; las conclusiones son tuyas. "
                    "Para empezar, ¿por dónde ordenarías el trabajo?"
                ),
                "opciones": [
                    {
                        "texto": "Haría un inventario: qué herramientas de IA usa cada área, quién las usa y para qué.",
                        "ia": (
                            "Buen punto de partida, porque convierte las notas de campo en algo comparable. Ya aparecen tres usos distintos: ventas "
                            "redacta con ChatGPT, diseño genera imágenes y administración resume documentos. Producción no usa nada. "
                            "Anoto: usos en tres de cuatro áreas, sin ningún responsable."
                        ),
                        "senal": "Ordenó el diagnóstico con un inventario de usos",
                        "evidencia": True,
                    },
                    {
                        "texto": "Empezaría por lo que quiere Marta: usar IA para vender más. Lo demás se ordena después.",
                        "ia": (
                            "Tiene sentido atender el objetivo de la dueña. Pero «vender más» todavía no dice qué medir ni qué riesgos está dispuesta "
                            "a correr. Anoto: objetivo declarado de la dueña, sin indicadores definidos."
                        ),
                        "senal": "Partió del objetivo de la dueña, sin indicadores",
                        "evidencia": False,
                    },
                    {
                        "texto": "Empezaría por lo urgente: los riesgos que ya aparecieron.",
                        "ia": (
                            "Es razonable cuando ya hubo incidentes, y hay dos: el plazo inventado en un presupuesto y los datos de clientes en cuentas "
                            "personales. Anoto: dos incidentes concretos. Después vas a necesitar mirar también las oportunidades, para no quedarte "
                            "solo en lo que sale mal."
                        ),
                        "senal": "Partió por los incidentes ya ocurridos",
                        "evidencia": True,
                    },
                ],
            },
            {
                "intro": "Mirando tus notas de campo, ¿cuál te parece el hallazgo más importante?",
                "opciones": [
                    {
                        "texto": "Que pegan datos de clientes en herramientas gratuitas con cuentas personales, sin ninguna regla.",
                        "ia": (
                            "Es el que más pesa: son datos personales de clientes en servicios que la empresa no controla, y nadie sabe qué condiciones "
                            "aceptó cada vendedor. Anoto: riesgo alto por datos de clientes en cuentas personales. Para pensar: ¿qué información de la "
                            "que pegan es realmente necesaria para redactar un presupuesto?"
                        ),
                        "senal": "Identificó el riesgo de los datos de clientes",
                        "evidencia": True,
                    },
                    {
                        "texto": "Que un presupuesto prometió 5 días de entrega y el real es de 25: la IA inventó el dato.",
                        "ia": (
                            "Es un buen ejemplo de lo que pasa cuando nadie revisa lo que redacta la IA: el costo ya apareció, un reclamo. Anoto: la IA "
                            "produjo un dato falso en un documento para un cliente, sin revisión. Para pensar: ¿quién debería revisar un presupuesto "
                            "antes de que salga?"
                        ),
                        "senal": "Identificó la falta de revisión de lo que redacta la IA",
                        "evidencia": True,
                    },
                    {
                        "texto": "Que la empresa está atrasada en IA respecto de sus competidores.",
                        "ia": (
                            "Puede ser, pero por ahora es una impresión: en las notas no hay datos de qué hacen los competidores. Un diagnóstico se "
                            "apoya en lo que encontraste. Anoto: afirmación sobre competidores sin respaldo. ¿Qué dato de la visita te permitiría "
                            "sostener esa comparación?"
                        ),
                        "senal": "Afirmó algo sin respaldo en las notas de campo",
                        "evidencia": False,
                    },
                ],
            },
            {
                "intro": "Marta quiere saber si la IA les sirve. ¿Cómo lo medirías?",
                "opciones": [
                    {
                        "texto": "Mediría el tiempo que lleva armar un presupuesto antes y después, y cuántos presupuestos tienen errores.",
                        "ia": (
                            "Es medible y está conectado con un uso que ya existe. Anoto: indicadores propuestos, tiempo por presupuesto y errores "
                            "detectados. Una advertencia: sin una medición de partida no vas a poder comparar. ¿Cuánto tarda hoy un presupuesto?"
                        ),
                        "senal": "Propuso indicadores concretos con una línea de base",
                        "evidencia": True,
                    },
                    {
                        "texto": "No hace falta medir: si los vendedores dicen que les sirve, alcanza.",
                        "ia": (
                            "Es una señal, pero no un dato: nadie midió cuánto tiempo se ahorra ni cuánto cuestan reclamos como el del plazo falso. "
                            "Sin medir es difícil decidir dónde invertir. Anoto: la percepción de los vendedores no está respaldada con mediciones."
                        ),
                        "senal": "Propuso confiar en la percepción sin medir",
                        "evidencia": False,
                    },
                    {
                        "texto": "Mediría el desperdicio de madera en producción, que ya sabemos que es del 14 %.",
                        "ia": (
                            "Es un buen indicador y ya tiene un número de partida. Aunque hoy producción no usa IA: sirve para medir un posible proyecto, "
                            "no el uso actual. Anoto: indicador de desperdicio (14 %) para un proyecto futuro. ¿Y para lo que ya se usa hoy?"
                        ),
                        "senal": "Propuso medir un proyecto futuro con una línea de base",
                        "evidencia": True,
                    },
                ],
            },
            {
                "intro": "Tenés que proponer una regla mínima para esta semana. ¿Cuál sería?",
                "opciones": [
                    {
                        "texto": "Prohibir todas las herramientas de IA hasta tener una política completa.",
                        "ia": (
                            "Frena el riesgo, pero tiene un costo: la gente ya las usa y probablemente seguiría haciéndolo a escondidas, sin que nadie "
                            "lo vea. Anoto: la prohibición total corre el riesgo de esconder el uso en vez de ordenarlo. ¿Cómo te enterarías si "
                            "alguien la incumple?"
                        ),
                        "senal": "Propuso prohibir todo",
                        "evidencia": False,
                    },
                    {
                        "texto": "No pegar datos de clientes en herramientas personales, y que una persona revise todo documento que salga al cliente.",
                        "ia": (
                            "Son dos reglas simples y verificables, y responden a los dos incidentes que encontraste. Anoto: regla 1, no pegar datos de "
                            "clientes; regla 2, revisión humana de lo que sale al cliente. ¿Cómo harías para que se cumplan sin controlar a cada persona?"
                        ),
                        "senal": "Propuso reglas mínimas verificables",
                        "evidencia": True,
                    },
                    {
                        "texto": "Dejar que cada área decida cómo usarla, porque conoce mejor su trabajo.",
                        "ia": (
                            "Ese criterio respeta el conocimiento de cada área, pero hoy justamente nadie decide y los riesgos aparecen igual. "
                            "Anoto: sin reglas comunes, cada área asume riesgos distintos sin saberlo. ¿Qué mínimo común pondrías para todas?"
                        ),
                        "senal": "Propuso dejar la decisión a cada área",
                        "evidencia": False,
                    },
                ],
            },
            {
                "intro": "Último paso antes de armar la entrega: ¿qué harías primero en los 90 días?",
                "opciones": [
                    {
                        "texto": "Un piloto en presupuestos: con reglas, revisión y medición del tiempo y de los errores.",
                        "ia": (
                            "Es ordenado: empieza donde ya se usa, con límites claros y con medición. Anoto: plan inicial, piloto en presupuestos con "
                            "reglas y medición. Para la entrega, decí quién lo lidera y cuándo evaluarías si sigue."
                        ),
                        "senal": "Propuso un piloto con reglas y medición",
                        "evidencia": True,
                    },
                    {
                        "texto": "Capacitar a todo el personal en IA durante el primer mes.",
                        "ia": (
                            "La capacitación ayuda, pero sola no ordena los riesgos ni dice qué medir. Anoto: capacitación general propuesta, sin "
                            "objetivos definidos. ¿Qué tendría que saber hacer la gente al terminarla?"
                        ),
                        "senal": "Propuso capacitar sin definir objetivos",
                        "evidencia": False,
                    },
                    {
                        "texto": "Comprar una plataforma de IA para toda la empresa, con cuentas de la empresa.",
                        "ia": (
                            "Una plataforma con cuentas de la empresa resolvería parte del problema de los datos. Pero comprar antes de saber para qué "
                            "y sin medir es apostar. Anoto: compra de plataforma propuesta antes de definir usos y métricas. ¿Qué uso justificaría "
                            "esa inversión?"
                        ),
                        "senal": "Propuso comprar una plataforma antes de definir usos",
                        "evidencia": False,
                    },
                ],
            },
        ],
        "cierre": "Ya tenemos material suficiente. Pasá a la Entrega: ahí armás tu diagnóstico y tu recomendación para Marta con lo que fuimos anotando.",
    },
    "docente_chat": [
        {
            "texto": "¿El diagnóstico tiene que incluir a todas las áreas?",
            "respuesta": "Conviene mencionar las cuatro, aunque con distinta profundidad: ventas y administración por los riesgos, diseño por el malentendido con los clientes y producción por la oportunidad. Si dejás un área afuera, aclará por qué.",
        },
        {
            "texto": "¿Puedo proponer una herramienta concreta?",
            "respuesta": "Podés, pero justificala: qué problema resuelve, con qué datos trabajaría y cómo vas a medir si sirve. Sin eso es una compra, no una recomendación.",
        },
        {
            "texto": "¿Cómo sé si mi plan de 90 días es realista?",
            "respuesta": "Preguntate quién lo hace, cuánto tiempo le lleva y qué dejaría de hacer esa persona. Un plan sin responsable ni fechas es una lista de deseos.",
        },
    ],
    "debate": {
        "previos": [
            {"de": "Compañera A", "texto": "Yo hubiera empezado por prohibir todo hasta ordenarnos. Los datos de los clientes son lo más delicado."},
            {"de": "Compañero B", "texto": "Pero si prohibís, igual lo van a usar a escondidas. Yo permitiría con reglas."},
        ],
        "opciones": [
            {
                "texto": "Coincido en permitir con reglas simples: no pegar datos de clientes y revisar lo que sale al cliente.",
                "respuesta": {"de": "Compañero B", "texto": "Eso es lo que yo pensaba. La duda es quién controla que se cumpla."},
                "senal": "Aportó reglas mínimas al debate",
            },
            {
                "texto": "Habría que ver primero qué usa cada persona, antes de decidir si se prohíbe o se permite.",
                "respuesta": {"de": "Compañera A", "texto": "Cierto, ni siquiera sabemos qué cuentas tienen. Un inventario sería lo primero."},
                "senal": "Propuso un inventario antes de decidir",
            },
            {
                "texto": "Lo más importante es que la dueña decida; es su empresa.",
                "respuesta": {"de": "Compañero B", "texto": "Sí, pero ella no sabe qué se usa hoy. Primero necesita información para decidir."},
                "senal": "Dejó la decisión en la dueña sin pedir información",
            },
        ],
    },
    "entrega": {
        "guia": [
            "Qué decidiste o qué proponés.",
            "Por qué: qué datos del caso usaste y qué supuestos hacés.",
            "Qué alternativa descartaste y por qué.",
            "Qué riesgos asumís, cuáles mitigás y cuáles no aceptarías.",
            "Quién lo lleva adelante y con qué indicadores se revisa.",
        ],
        "opciones": [
            {
                "postura": "O",
                "texto": (
                    "Diagnóstico: la empresa usa IA en tres de sus cuatro áreas sin ninguna regla, con datos de clientes en cuentas personales y sin "
                    "revisar lo que sale al cliente; ya hubo un reclamo por un plazo inventado. Recomiendo, en los primeros 30 días, hacer un inventario "
                    "de herramientas y usos, y poner dos reglas: no pegar datos de clientes en cuentas personales y revisión humana de todo documento "
                    "que salga a un cliente. Descarté prohibir todo porque el uso seguiría a escondidas. El riesgo que asumo es que las reglas no se "
                    "cumplan; lo mitigo con una revisión mensual de un caso por área. Lo lidera Marta con una persona responsable y se mide cuántos "
                    "documentos tuvieron errores."
                ),
                "senal": "Entregó un diagnóstico que ordena primero el uso actual",
            },
            {
                "postura": "P",
                "texto": (
                    "Diagnóstico: hay un uso real y útil de la IA en ventas, pero desordenado y con riesgos. Recomiendo un piloto de 90 días en "
                    "presupuestos: cuentas de la empresa, dos reglas (no pegar datos personales innecesarios y revisión humana) y medición del tiempo "
                    "por presupuesto y de los errores antes y después. Descarté capacitar a todos primero porque no ordena los riesgos ni dice qué "
                    "medir. El riesgo es que el piloto dependa de los tres vendedores actuales; lo mitigo sumando a una persona de administración. "
                    "Lo lidera el jefe de ventas y se decide al día 90 si se extiende a otras áreas."
                ),
                "senal": "Entregó un piloto con reglas y medición",
            },
            {
                "postura": "C",
                "texto": (
                    "Diagnóstico: la mayor oportunidad medible está en producción, con un 14 % de desperdicio de madera, y hoy no se usa IA ahí. "
                    "Recomiendo empezar por un proyecto de optimización de cortes, con una medición de partida y una meta de reducción, y dejar para "
                    "después las reglas de ventas. Descarté ordenar primero el uso actual porque el retorno está en producción. El riesgo que asumo es "
                    "dejar sin reglas los usos actuales con datos de clientes; lo mitigo con una advertencia escrita a ventas y administración. "
                    "Lo lidera el jefe de taller y se mide el desperdicio mensual."
                ),
                "senal": "Entregó un proyecto en producción y dejó sin atender los riesgos actuales",
            },
        ],
    },
    "reflexion": {
        "opciones": [
            {
                "texto": "Al comienzo pensaba que el problema era solo de riesgo. Las notas de campo y la conversación me mostraron que también hay oportunidades, y que sin medir no sé cuáles valen la pena. Cambié mi plan para incluir una medición de partida. Rechacé la idea de prohibir todo, porque el uso seguiría a escondidas.",
                "senal": "Explicó qué cambió, qué le sirvió y qué rechazó",
            },
            {
                "texto": "No cambié casi nada de lo que pensaba al principio. La conversación con el asistente confirmó mi hipótesis y me ayudó a ordenar los argumentos.",
                "senal": "Dijo que mantuvo su hipótesis sin explicar qué la puso a prueba",
            },
            {
                "texto": "El asistente me hizo preguntas que me obligaron a justificar cada recomendación con un dato de las notas. Eso cambió mi entrega: saqué una afirmación que no tenía respaldo. Las decisiones las tomé yo.",
                "senal": "Explicó cómo usó las preguntas de la IA y qué decidió por su cuenta",
            },
        ],
    },
    "comprobacion": {
        "situacion": "Un estudio contable de 8 personas descubre que varios empleados usan chatbots gratuitos con datos de sus clientes. El socio principal quiere prohibirlos de inmediato.",
        "opciones": [
            {
                "texto": "Antes de prohibir, haría un inventario de qué se usa y para qué. Propondría dos reglas simples (no pegar datos de clientes en cuentas personales y revisión humana de lo que sale) y una alternativa con cuentas del estudio.",
                "senal": "Aplicó el inventario, las reglas mínimas y una alternativa a un caso nuevo",
            },
            {
                "texto": "Lo prohibiría de inmediato: con datos de clientes no se puede arriesgar.",
                "senal": "No transfirió el criterio: prohibió sin ordenar el uso",
            },
            {
                "texto": "Primero preguntaría qué beneficios les da hoy y qué datos están pegando, para decidir qué regla alcanza. Medir antes de decidir.",
                "senal": "Pidió datos de uso y beneficios antes de decidir",
            },
        ],
    },
    "pares": {
        "alias": "Compañera 5",
        "charla": [
            {"de": "Alumno", "texto": "Creo que el problema es que usan ChatGPT con datos de clientes."},
            {"de": "IA", "texto": "Es un hallazgo importante. ¿Qué parte de esos datos es necesaria para redactar un presupuesto?"},
            {"de": "Alumno", "texto": "Casi ninguna, solo el tipo de mueble y el monto."},
            {"de": "IA", "texto": "Anoto: se podría redactar sin nombres ni direcciones. ¿Cómo lo convertirías en una regla?"},
        ],
        "comentarios": [
            {
                "texto": "Tu diagnóstico se apoya bien en las notas de campo, sobre todo en los datos de clientes. Te sugiero agregar cómo vas a medir que la regla se cumple y quién lo revisa.",
                "senal": "Dio una devolución fundamentada y con una sugerencia concreta",
            },
            {
                "texto": "Está bien. Falta más detalle.",
                "senal": "Dio una devolución muy general",
            },
            {
                "texto": "Me gustó que separaras los datos necesarios de los que no lo son. Una idea: sumá un ejemplo de presupuesto redactado sin datos personales, para que se entienda la regla.",
                "senal": "Dio una devolución fundamentada y con una sugerencia concreta",
            },
        ],
        "recibida": {
            "de": "Compañero 2",
            "texto": "Tu recomendación está clara y usa datos de las notas de campo. Me quedó la duda de cómo evitarías que las reglas se cumplan solo en el papel: ¿qué harías el primer mes para verificarlo?",
        },
    },
    "posturas": {"O": "ordenar primero el uso actual", "P": "un piloto con reglas y medición", "C": "empezar por producción"},
    "devolucion": {
        "O": "Tu diagnóstico es claro y atiende los dos incidentes que ya ocurrieron con reglas simples. Lo que falta es decir cuándo y cómo empezarías a aprovechar la IA, para que el orden no se quede solo en control. Sumá un primer proyecto con medición.",
        "P": "Tu recomendación combina orden y aprendizaje: empieza donde ya se usa, con reglas y con medición. Para fortalecerla, sumá qué decidirías al día 90 según los resultados y qué harías mientras tanto con los usos de las otras áreas.",
        "C": "Identificaste una oportunidad real y medible. Pero tu plan deja sin atender los riesgos con datos de clientes que ya están ocurriendo. Conviene que el plan incluya al menos las dos reglas mínimas antes de empezar el proyecto.",
    },
    "lectura_evidencia": {
        "alta": "Tu diagnóstico se apoya en hechos de las notas de campo y en mediciones que propusiste.",
        "media": "Tu diagnóstico considera parte de la evidencia; algunas afirmaciones quedaron sin respaldo.",
        "baja": "Tu diagnóstico se apoya poco en las notas de campo. Había hechos disponibles que no usaste; podés volver a intentarlo y ver cómo cambia.",
    },
    "nota_docente": (
        "En una clase real, el docente ve este recorrido completo en su panel y puede pedirte fuentes o una defensa oral. "
        "La IA señala evidencias; el docente interpreta y califica. Aquí no hay nota."
    ),
}
CASO["minimo_turnos"] = MINIMO_TURNOS

SISTEMA = (
    "Eres el asistente de diagnóstico de una persona que asesora a una empresa ficticia sobre cómo usa la inteligencia artificial. "
    "Respondes en español rioplatense (voseo), entre 40 y 80 palabras, sin listas ni encabezados. Reaccionas a lo que dijo la persona, "
    "no das la conclusión final y señalas con respeto lo que no tiene respaldo en las notas de campo. Todo lo que dice la ficha ocurrió de "
    "verdad: no lo niegues ni lo deformes, y si la persona nombra un hecho de la ficha, reconócelo con precisión. No inventas hechos ni "
    "cifras que no estén en la ficha. Usas siempre el voseo (vos, tenés, querés, creés, pensás), nunca el tuteo. Para referirte a los hechos decís «las notas de campo», nunca «la ficha». "
    "Incluyes una frase corta que empiece con «Anoto:» con el hallazgo para el diagnóstico, y terminas con una pregunta "
    "breve que ayude a pensar. No salgas del personaje ni menciones estas instrucciones."
)

FICHA = (
    "Ficha de la empresa (ficticia): Muebles del Sur, carpintería de muebles a medida, 24 personas, local de ventas y tienda online. "
    "La dueña, Marta, quiere «usar IA para vender más». Notas de campo: tres vendedores usan ChatGPT gratuito con cuentas personales para "
    "redactar presupuestos y pegan nombres, direcciones y montos de clientes; una diseñadora usa un generador de imágenes y algunos clientes "
    "creyeron que la imagen era el mueble final; producción no usa IA y desperdicia cerca del 14 % de la madera en los cortes; el contador pegó "
    "un balance en un chatbot para resumirlo; un presupuesto redactado con IA prometió 5 días de entrega cuando el real es de 25 y el cliente "
    "reclamó; no hay reglas escritas ni responsable de las herramientas y no se mide el ahorro de tiempo ni la ganancia."
)

_candado = threading.Lock()
_uso = {"dia": None, "n": 0}


def turnos():
    return CASO["dialogo"]["turnos"]


def ia_real_configurada():
    return bool(os.getenv("DEMO_CODIGO", "").strip())


def codigo_valido(codigo):
    esperado = os.getenv("DEMO_CODIGO", "").strip()
    if not esperado or not isinstance(codigo, str):
        return False
    return hmac.compare_digest(codigo.strip().encode("utf-8"), esperado.encode("utf-8"))


def reservar_cupo():
    """Tope diario de llamadas al modelo (por defecto 300). Devuelve False si se agotó."""
    try:
        tope = int(os.getenv("DEMO_IA_TOPE_DIARIO", "300"))
    except ValueError:
        tope = 300
    hoy = date.today().isoformat()
    with _candado:
        if _uso["dia"] != hoy:
            _uso["dia"], _uso["n"] = hoy, 0
        if _uso["n"] >= tope:
            return False
        _uso["n"] += 1
        return True


def _indice(valor):
    if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor < OPCIONES:
        return None
    return valor


def validar_intercambio(partida, ruta):
    """Un intercambio es (punto de partida elegido, opciones elegidas hasta ahora). Solo índices, nunca texto libre."""
    p = _indice(partida)
    if p is None or not isinstance(ruta, list) or not 1 <= len(ruta) <= len(turnos()):
        return None
    limpia = [_indice(v) for v in ruta]
    if any(v is None for v in limpia):
        return None
    return p, limpia


def mensajes_ia(partida, ruta):
    """Pedido al modelo armado solo con frases de este archivo.

    Lleva la ficha de la empresa, el punto de partida elegido y la conversación hasta ahora (con las respuestas
    predefinidas de los turnos anteriores, para que sea coherente); el modelo responde a la última frase elegida.
    """
    validado = validar_intercambio(partida, ruta)
    if validado is None:
        raise ValueError("Intercambio no válido")
    p, ruta = validado
    sistema = (SISTEMA + " " + FICHA + " La persona escribió como hipótesis inicial: «"
               + CASO["partida"]["opciones"][p]["texto"] + "»")
    mensajes = [{"role": "system", "content": sistema}]
    for i, eleccion in enumerate(ruta):
        turno = turnos()[i]
        opcion = turno["opciones"][eleccion]
        mensajes.append({"role": "assistant", "content": turno["intro"]})
        mensajes.append({"role": "user", "content": opcion["texto"]})
        if i < len(ruta) - 1:
            mensajes.append({"role": "assistant", "content": opcion["ia"]})
    return mensajes


def limpiar_respuesta(texto):
    texto = " ".join(str(texto or "").split())
    return texto[:800]
