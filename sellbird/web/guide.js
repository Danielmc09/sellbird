// Guía: cómo funciona la herramienta, paso a paso, para principiantes.
// Está escrita directamente en español. Cada tema tiene: qué es, cómo se usa
// (pasos numerados), un ejemplo, qué esperar y a qué pantalla ir.
// Los nombres de pantallas son los que ves en el menú de abajo.
window.GUIDE = {
  intro: [
    'Esta guía explica, sin tecnicismos, qué hace la herramienta, qué puede hacer hoy y cómo usar cada parte. ' +
    'Léela en orden la primera vez; después úsala como consulta. No es el asistente de arranque: ese está en Hoy, en «Tu camino».',
  ],
  // Resumen del ciclo completo, en palabras simples.
  cycle: [
    ['Eliges un mercado', 'Un país y sus ciudades (por ejemplo, Colombia: Bogotá y Medellín). Define idioma, trato y reglas.'],
    ['Buscas negocios', 'La herramienta encuentra inmobiliarias (o lo que busques) en Google Maps y guarda su sitio web, teléfono y datos.'],
    ['Revisa y califica', 'Lee el sitio de cada negocio, busca al dueño y su correo, y le pone una nota de qué tan bien encaja contigo.'],
    ['Escribe los mensajes', 'Claude redacta un correo corto y personal para cada persona, más los seguimientos.'],
    ['Tú apruebas', 'Nada sale sin que lo veas y lo apruebes en «Esperan por ti» (salvo que enciendas el piloto automático).'],
    ['Se envía con cuidado', 'Con límite diario, horas tranquilas, pausas entre correos y sin escribirle a quien pidió que no.'],
    ['Respuestas', 'Lee las respuestas, entiende si hay interés, objeción o baja, y te deja el siguiente paso listo.'],
  ],
  topics: [
    {
      id: 'g-base', title: '1. Antes de empezar',
      items: [
        {
          h: 'Cómo se abre el panel',
          what: 'El panel es esta pantalla web. Corre en tu computador dentro de Docker, así no instalas nada más.',
          steps: [
            'Abre una terminal en la carpeta del proyecto.',
            'Escribe: docker compose -f docker-compose.crm.yml up -d',
            'Abre en tu navegador la dirección privada que aparece en los registros (docker compose -f docker-compose.crm.yml logs crm). Termina en #token=… y es solo tuya: no la compartas.',
          ],
          example: 'Si cierras la pestaña, vuelves a abrir la misma dirección privada y todo sigue donde lo dejaste.',
          expect: 'Verás «Hoy» con tu camino de configuración. Los datos quedan guardados en una base local; apagar el computador no los borra.',
          go: ['today', 'Ir a Hoy'],
        },
        {
          h: 'Los siete lugares del menú de abajo',
          what: 'El menú de abajo tiene siete lugares. Cada uno agrupa pantallas relacionadas.',
          steps: [
            'Hoy: lo que necesita tu decisión ahora y tu camino de configuración.',
            'Salientes: todo lo que sale: esperan por ti (aprobar), respuestas, campañas, buscar negocios, señales y redes.',
            'Entrantes: lo que llega a ti: leads de formularios, textos y menciones de tu marca.',
            'Personas: cada contacto y cada empresa, con su historia.',
            'Calendario: reuniones agendadas y seguimientos.',
            'Números: resultados y uso del modelo (cuánto de tu plan de Claude se gasta).',
            'Configuración: conectar correo, claves, límites, tu empresa, tu agente y esta guía.',
          ],
          example: 'Regla útil: si algo espera tu OK, está en Salientes → «Esperan por ti».',
          expect: 'Los números pequeños sobre los íconos son pendientes. Si no hay número, no hay nada que hacer ahí.',
          go: ['outbox', 'Ir a Esperan por ti'],
        },
      ],
    },
    {
      id: 'g-find', title: '2. Encontrar clientes',
      items: [
        {
          h: 'Elegir el mercado (país y ciudades)',
          what: 'Un mercado es un paquete: país, ciudades, idioma, trato (usted, tú o vos), horario y reglas de privacidad. Hay Colombia, México, Chile, Perú, Argentina, España, Estados Unidos y Canadá.',
          steps: [
            'Ve a Salientes → Buscar negocios.',
            'En la tarjeta «Mercado», elige el país.',
            'Marca las ciudades donde quieres buscar (puedes empezar con una sola).',
            'Pulsa aplicar. Esto fija el idioma de los correos y el país de las búsquedas.',
          ],
          example: 'Para Quolix: Colombia, ciudad Bogotá. Los correos saldrán en español con «usted».',
          expect: 'Aplicar un mercado cambia ciudades, términos de búsqueda e idioma. No toca tus límites de envío ni la lista de no contactar. Las normas del país son un recordatorio, no asesoría legal.',
          go: ['discover', 'Ir a Buscar negocios'],
        },
        {
          h: 'Buscar negocios (Apify Google Maps y otras fuentes)',
          what: 'Es el único paso que puede costar dinero, por eso siempre te muestra el costo estimado antes y respeta un tope que tú fijas. La fuente principal para Latinoamérica es Apify Google Maps.',
          steps: [
            'Conecta tu clave de Apify (Hoy → Tu camino → Conectar, o Configuración → Modo de envío y claves). La clave se guarda en tu equipo, nunca en el código.',
            'En Buscar negocios, elige la fuente «Apify Google Maps».',
            'Pon un límite pequeño la primera vez (por ejemplo 20) y un tope de gasto bajo (por ejemplo 1 dólar).',
            'Pulsa ejecutar. La búsqueda tarda unos minutos y puedes dejar la pantalla.',
          ],
          example: '«20 negocios en Bogotá» con tope de 1 USD: sirve para ver si los resultados son los que quieres antes de gastar más.',
          expect: 'Los negocios aparecen en Personas → Empresas. Las que no tienen sitio web igual se guardan. Hay otras fuentes (OpenStreetMap gratis, DataForSEO, Serper); la pantalla compara costo y calidad.',
          go: ['discover', 'Ir a Buscar negocios'],
        },
        {
          h: 'Lector de páginas web (Nimbleway)',
          what: 'Cuando el sitio de un negocio carga con JavaScript o bloquea lectores simples, Sellbird puede usar Nimbleway para leerlo. Sin esa clave, usa la lectura normal.',
          steps: [
            'Consigue tu clave de Nimbleway.',
            'Pégala en Hoy → Tu camino → Conectar (o en Modo de envío y claves).',
            'No necesitas hacer nada más: se usa solo cuando hace falta.',
          ],
          example: 'Una inmobiliaria con página hecha en Wix que no muestra el correo en la lectura simple: con Nimbleway sí se ve.',
          expect: 'Más correos y dueños encontrados. Es opcional: la herramienta funciona sin esta clave.',
          go: ['settings', 'Ir a Modo de envío y claves'],
        },
        {
          h: 'Señales y nota de encaje',
          what: 'Una señal es un dato sobre un negocio (¿tiene reserva en línea? ¿anuncia en Google? ¿cuántas reseñas?). Con las señales que tú confirmas se calcula qué tan bien encaja cada negocio.',
          steps: [
            'Ve a Salientes → Señales.',
            'Lee las señales propuestas: cada una explica qué es y si cuesta algo.',
            'Confirma las que importan (las gratuitas son un buen comienzo). Nada se recolecta sin tu confirmación.',
            'Más abajo, el «constructor de cohortes» te deja armar una lista: «tiene esto, no tiene aquello» y cuenta cuántos coinciden.',
          ],
          example: 'Para vender un agente de WhatsApp: confirma «sin chat en el sitio» y «tiene anuncios»; la lista mostrará inmobiliarias que invierten en anuncios pero no atienden por chat.',
          expect: 'Cada negocio tendrá una nota y las razones de esa nota; así sabes por qué se le escribe o no.',
          go: ['signals', 'Ir a Señales'],
        },
        {
          h: 'Empresas y personas',
          what: 'Aquí ves todo lo encontrado: cada empresa con su nota, y cada persona (dueño o contacto) con su correo y su estado.',
          steps: [
            'Personas → Empresas: lista de negocios, con el motivo si no se contactó.',
            'Personas → Personas: contactos. Abre uno para ver su historia completa.',
            'Cada correo tiene una etiqueta: verificado, catch-all o suposición. Solo los entregables se envían.',
            'Si tienes tu propia lista, el botón de importar la carga sin escribirle a nadie.',
          ],
          example: 'Abre una persona y verás: de dónde salió, qué correo se le escribió, qué respondió y su etapa (nuevo, conversando, reunión, propuesta, ganado, perdido).',
          expect: 'Puedes exportar la lista a CSV aunque nunca envíes nada desde aquí.',
          go: ['prospects', 'Ir a Personas'],
        },
        {
          h: 'Tu empresa y tu oferta',
          what: 'Aquí le dices a Sellbird qué vendes, a quién y qué ofreces gratis en el primer correo. De esto depende la calidad de todo lo que escribe.',
          steps: [
            'Ve a Configuración → Tu empresa.',
            'Revisa el nombre, qué vendes y a quién (industria, ciudades, cargos).',
            'En «Tu oferta», escribe una cosa concreta, útil y rápida de entregar (no un descuento ni una demo genérica).',
            'Mira el correo de ejemplo y ajústalo hasta que suene a ti.',
          ],
          example: 'Oferta: «un diagnóstico de 10 minutos de cuántos mensajes de WhatsApp se quedan sin responder fuera de horario».',
          expect: 'Todos los correos nuevos terminarán con esa oferta.',
          go: ['company', 'Ir a Tu empresa'],
        },
      ],
    },
    {
      id: 'g-mail', title: '3. Correo: conectar, escribir y aprobar',
      items: [
        {
          h: 'Conectar tu correo (sin Google Cloud)',
          what: 'Sellbird envía desde tu propio buzón y lee las respuestas ahí mismo. Lo más sencillo es SMTP + IMAP con una contraseña de aplicación.',
          steps: [
            'Ve a Configuración → Modo de envío y claves → «Buzón SMTP + IMAP».',
            'Elige tu proveedor (Gmail/Workspace, Zoho, Fastmail, Yahoo).',
            'Pega tu correo y una contraseña de aplicación (el texto de ayuda dice dónde crearla). No es tu contraseña normal.',
            'Pulsa «Probar conexión»: no envía nada, solo comprueba el envío y la lectura y te dice qué falla.',
            'Cuando salga bien, pulsa «Guardar».',
          ],
          example: 'Recomendado: un buzón en un dominio secundario dedicado a prospección, nunca el correo principal de la empresa.',
          expect: 'El buzón aparece en Configuración → Buzones. Todo correo sigue esperando tu aprobación.',
          go: ['settings', 'Ir a Modo de envío y claves'],
        },
        {
          h: 'Cómo se redacta un correo',
          what: 'Claude escribe a cada persona usando lo que Sellbird encontró de su negocio. El primer correo tiene máximo 60 palabras: una observación, lo que le cuesta y una oferta. Los seguimientos son más cortos. En mercados de habla hispana sale en español con el trato del país.',
          steps: [
            'Pasa solo: cuando hay personas calificadas con correo entregable, se redactan.',
            'Cada correo incluye debajo una línea de dónde salió el dato y cómo darse de baja (Ley 1581 en Colombia).',
            'Puedes ver y editar los textos de ejemplo en Salientes → Campañas.',
          ],
          example: '«Hola Laura, vi que su inmobiliaria publica en Fincaraíz y Metrocuadrado pero el sitio no tiene chat. ¿Le sirve un diagnóstico gratis de…?»',
          expect: 'Tonos y frases tipo robot están prohibidos por reglas internas. Si no te gusta el estilo, se ajusta en las plantillas de reglas.',
          go: ['campaigns', 'Ir a Campañas'],
        },
        {
          h: 'La bandeja de aprobación («Esperan por ti»)',
          what: 'Es la puerta de seguridad. Todo correo (y mensaje de WhatsApp) espera aquí hasta que tú lo apruebes.',
          steps: [
            'Ve a Salientes → Esperan por ti.',
            'Lee cada mensaje. Si hay un dato del sitio del negocio, verifícalo en su página.',
            'Aprueba, edita o rechaza. Puedes aprobar varios a la vez.',
            'Lo aprobado sale en la próxima vuelta, respetando límites y horas tranquilas.',
          ],
          example: 'Empieza aprobando 3 o 4 a mano para ver cómo escribe antes de aprobar más.',
          expect: 'Verás la hora programada de cada envío. Nunca salen todos juntos: hay pausas entre uno y otro.',
          go: ['outbox', 'Ir a Esperan por ti'],
        },
        {
          h: 'Seguimientos (cadencias)',
          what: 'Si la persona no responde, Sellbird envía una secuencia: por defecto tres correos (observación, nuevo ángulo y cierre corto). La secuencia se detiene sola si responde, agenda una reunión o pide la baja.',
          steps: [
            'No hay que programarlos: salen de la misma bandeja de aprobación.',
            'Si respondió alguien de la misma empresa, también se detienen los demás.',
            'La cantidad de correos de la secuencia se cambia en la configuración.',
          ],
          example: 'Día 1: primer correo. Día 4: otro ángulo. Día 9: cierre breve. Si responde el día 2, los otros se cancelan.',
          expect: 'En Campañas ves cuántos van enviados y cuántos pendientes.',
          go: ['campaigns', 'Ir a Campañas'],
        },
        {
          h: 'Piloto automático (opcional)',
          what: 'Con el piloto automático, Sellbird envía sin pedirte aprobar cada correo. Sigue respetando límites diarios, horas tranquilas y bajas; retiene lo que enlaza a dominios raros.',
          steps: [
            'Primero aprueba a mano varios lotes.',
            'Ve a Configuración → Modo de envío y claves.',
            'Para encenderlo tienes que escribir la palabra «autopilot»; para apagarlo basta un clic.',
          ],
          example: 'Solo tiene sentido cuando ya confías en la calidad de los correos.',
          expect: 'Lo que Sellbird no pueda enviar con seguridad aparece igual en «Esperan por ti».',
          go: ['settings', 'Ir a Modo de envío y claves'],
        },
      ],
    },
    {
      id: 'g-replies', title: '4. Respuestas y reuniones',
      items: [
        {
          h: 'Leer y contestar respuestas',
          what: 'Sellbird lee tu buzón, entiende cada respuesta (interés, pregunta, objeción, referido, baja) y prepara una contestación para tu aprobación.',
          steps: [
            'Ve a Salientes → Respuestas.',
            'Abre una conversación: verás el hilo y el borrador propuesto.',
            'Aprueba o edita el borrador.',
          ],
          example: 'Si alguien escribe «¿cuánto cuesta?», el borrador responde con el precio y propone una llamada corta.',
          expect: 'Quien pide la baja se bloquea para siempre (correo y número). Los rebotes se marcan y se detienen los envíos a esa dirección.',
          go: ['conversations', 'Ir a Respuestas'],
        },
        {
          h: 'Calendario y reuniones',
          what: 'Cuando alguien acepta una llamada, la reunión queda registrada y se detienen los seguimientos.',
          steps: [
            'Ve a Calendario para ver reuniones y fechas.',
            'En la ficha de una persona puedes cambiar su etapa a propuesta o ganado.',
          ],
          example: 'Mueve a «ganado» a quien firmó; así los números de resultados quedan correctos.',
          expect: 'Los números de Números → Resumen se actualizan solos.',
          go: ['calendar', 'Ir a Calendario'],
        },
      ],
    },
    {
      id: 'g-whatsapp', title: '5. WhatsApp y HubSpot',
      items: [
        {
          h: 'WhatsApp (API Cloud de Meta)',
          what: 'Envía y recibe mensajes de WhatsApp con la API oficial de Meta. Cada mensaje también espera tu aprobación y solo va a quien dio su sí o escribió primero.',
          steps: [
            'En Configuración → Modo de envío y claves → WhatsApp pon el token y el ID del número (el número interno de Meta, no el teléfono).',
            'Pulsa «Probar conexión»: lee el nombre del número y no envía nada.',
            'Registra tus plantillas aprobadas en Meta en la configuración y enciende el canal.',
            'Para recibir respuestas, configura también los secretos del webhook y el túnel HTTPS (docs/crm.md lo explica con comandos).',
          ],
          example: 'Fuera de las 24 horas desde el último mensaje de la persona, solo puede salir una plantilla aprobada por Meta.',
          expect: 'Nunca sale un primer mensaje en frío sin un sí registrado, ni a quien escribió «baja» o «STOP», ni en horas tranquilas.',
          go: ['settings', 'Ir a Modo de envío y claves'],
        },
        {
          h: 'HubSpot',
          what: 'HubSpot es el tablero comercial de tus socios; Sellbird sigue siendo el motor que envía. Cada lead nuevo y cada cambio de etapa se escribe en HubSpot.',
          steps: [
            'En HubSpot crea una app privada con permisos de contactos.',
            'Pon el token en Modo de envío y claves → HubSpot y pulsa «Probar conexión» (solo lee).',
            'Enciende la integración en la configuración.',
          ],
          example: 'Si un socio mueve un trato a «Demo agendada» en HubSpot, Sellbird deja de escribirle a esa persona.',
          expect: 'No se duplican contactos: si ya existe se actualiza.',
          go: ['settings', 'Ir a Modo de envío y claves'],
        },
        {
          h: 'Leads de formularios, textos y menciones',
          what: 'Entrantes reúne a quienes te buscan a ti: formularios de tu sitio, textos de quienes aceptaron, y menciones de tu marca en la web.',
          steps: [
            'Leads: envía los correos de tu formulario a un buzón que Sellbird lee; cada envío es un lead con respuesta lista para aprobar.',
            'Textos: por tu propia cuenta de Twilio, solo a quienes dieron su sí.',
            'Menciones: escribe el nombre de tu marca y Sellbird busca varias veces al día (Hacker News, noticias, Reddit, YouTube).',
          ],
          example: 'Una mención en un foro sobre tu producto puede convertirse en un lead con un clic.',
          expect: 'Sellbird no publica por ti: los borradores los publicas tú.',
          go: ['leads', 'Ir a Entrantes'],
        },
        {
          h: 'Redes sociales',
          what: 'Sellbird guarda guías para LinkedIn, Instagram y otras redes y redacta borradores. Nunca publica solo ni guarda tus contraseñas.',
          steps: [
            'Ve a Salientes → Redes.',
            'Enciende las guías que quieras usar.',
            'Aprueba el borrador, cópialo y publícalo tú.',
          ],
          example: 'Un borrador de publicación semanal con un caso real de tus clientes.',
          expect: 'Nunca inventa clientes, citas ni números.',
          go: ['social', 'Ir a Redes'],
        },
      ],
    },
    {
      id: 'g-safe', title: '6. Seguridad, límites y entregabilidad',
      items: [
        {
          h: 'Límites, horas tranquilas y lista de no contactar',
          what: 'Sellbird nunca envía de más: hay un tope diario, horas tranquilas (por defecto 22:00 a 07:00 de tu zona) y una lista de gente a la que nunca volverá a escribir.',
          steps: [
            'Configuración → Límites y reglas: mira y ajusta el tope diario.',
            'Configuración → Bajas y rebotes: todos los bloqueados y por qué.',
            'Hay un interruptor de pausa general para todo el envío.',
          ],
          example: 'Con tope de 20 al día, el correo 21 espera hasta mañana.',
          expect: 'Si demasiados correos rebotan, el envío se pausa solo.',
          go: ['limits', 'Ir a Límites y reglas'],
        },
        {
          h: 'Registros de correo y calentamiento',
          what: 'Para que tus correos no caigan en spam, el dominio necesita registros SPF, DKIM y DMARC, y un buzón nuevo necesita semanas de «calentamiento» antes de escribir en frío.',
          steps: [
            'Configuración → Dominios y registros de correo: te dice qué falta y qué cambiar en tu proveedor de dominio.',
            'Sellbird nunca cambia tu DNS: tú lo haces.',
            'Usa un servicio de calentamiento (el panel recomienda uno) durante 2 a 4 semanas.',
          ],
          example: 'Un dominio nuevo con buzón sin calentar: empieza con 5 a 10 correos al día y sube poco a poco.',
          expect: 'Una lista con verde/ámbar/rojo por cada registro.',
          go: ['records', 'Ir a Dominios y registros de correo'],
        },
        {
          h: 'Privacidad y datos personales',
          what: 'Los correos incluyen de dónde salió el dato y cómo darse de baja. Los registros del sistema enmascaran correos y teléfonos. Las claves viven solo en tu equipo.',
          steps: [
            'Nunca pegues claves en un chat: usa las pantallas de Modo de envío y claves.',
            'Revisa que tu línea de origen y de baja estén en la configuración (Hoy te avisa si faltan).',
          ],
          example: 'Colombia: Ley 1581 de 2012 (Habeas Data).',
          expect: 'La puerta de envío bloquea un correo si falta la línea de origen.',
          go: ['neveremail', 'Ir a Bajas y rebotes'],
        },
      ],
    },
    {
      id: 'g-agent', title: '7. Tu agente, números y avanzado',
      items: [
        {
          h: 'Tu agente (Claude u otro)',
          what: 'Puedes conectar tu agente de código para pedirle cosas como «¿qué necesita mi atención?». Puede leer, proponer y redactar; no puede aprobar, enviar ni encender el piloto automático.',
          steps: [
            'Configuración → Tu agente → Conectar.',
            'Ahí mismo ves todo lo que hizo y un interruptor para cortarlo.',
          ],
          example: 'Pregúntale: «Revisa mi configuración y dime qué falta».',
          expect: 'Las decisiones importantes siempre quedan en tus clics.',
          go: ['agent', 'Ir a Tu agente'],
        },
        {
          h: 'Números y uso del modelo',
          what: 'Resultados del embudo (encontrados, calificados, contactados, respuestas, reuniones) y cuánto de tu plan de Claude se está usando.',
          steps: [
            'Números → Resumen: el embudo y la lista de resultados.',
            'Números → Uso del modelo: gasto por tarea.',
          ],
          example: 'Si el uso sube mucho, baja el límite diario de uso en la configuración.',
          expect: 'Sellbird deja margen para que tú sigas usando Claude.',
          go: ['numbers', 'Ir a Números'],
        },
        {
          h: 'Eventos y webhooks, y todo lo que hace Sellbird',
          what: 'Cada respuesta, lead nuevo, reunión y cambio de etapa puede avisar a tus otras herramientas (Zapier, Slack, un CRM). «Todo lo que hace Sellbird» lista todas las funciones y qué falta por encender.',
          steps: [
            'Configuración → Eventos y webhooks: añade la dirección y revisa los envíos.',
            'Configuración → Todo lo que hace Sellbird: un repaso general.',
          ],
          example: 'Cada reunión agendada puede llegar a un canal de Slack.',
          expect: 'El secreto de firma lo escribes tú en tu archivo de claves.',
          go: ['events', 'Ir a Eventos y webhooks'],
        },
      ],
    },
  ],
  limits: [
    'No envía nada sin tu aprobación (salvo piloto automático).',
    'No publica en redes por ti ni guarda tus contraseñas.',
    'No compra nada ni inicia búsquedas de pago sin tu confirmación y tope.',
    'No escribe a quien pidió la baja, ni a números sin un sí registrado.',
    'No te da asesoría legal: las normas de cada país son recordatorios.',
    'No cambia tu DNS ni tus cuentas por ti.',
  ],
  faq: [
    ['No veo resultados al buscar negocios', 'Revisa que la clave de Apify esté conectada y que el país y la ciudad estén aplicados. Prueba con un límite pequeño y revisa Hoy: ahí aparece el motivo.'],
    ['Un correo no sale', 'Mira «Esperan por ti»: puede estar sin aprobar. Luego revisa el tope diario, las horas tranquilas y que el correo no sea una suposición sin verificar.'],
    ['La prueba de conexión del correo falla', 'Casi siempre es la contraseña de aplicación (no la normal) o que IMAP no está activado en tu proveedor. El mensaje de la prueba dice cuál de los dos falla.'],
    ['Veo algo en inglés', 'Cambia el idioma en Configuración → Idioma. Si ves un texto en inglés, anótalo y dínoslo para traducirlo.'],
    ['No sé por dónde seguir', 'Ve a Hoy: «Tu camino» te dice el siguiente paso y «Abrir la guía» lo muestra a pantalla completa.'],
  ],
  glossary: [
    ['Lead', 'Persona que te contactó a ti (no la que tú buscaste).'],
    ['Señal', 'Dato sobre un negocio, por ejemplo «tiene reserva en línea».'],
    ['Cohorte', 'Lista armada con señales: «tiene A y no tiene B».'],
    ['Bandeja de aprobación', 'Donde esperan los mensajes hasta tu OK.'],
    ['Piloto automático', 'Envío sin aprobar uno por uno.'],
    ['SMTP / IMAP', 'Las dos «puertas» del correo: SMTP envía, IMAP lee.'],
    ['SPF, DKIM, DMARC', 'Registros que prueban que tus correos son tuyos y evitan el spam.'],
    ['Calentamiento', 'Semanas de uso gradual de un buzón nuevo antes de escribir en frío.'],
    ['Webhook', 'Aviso automático de Sellbird a otra herramienta cuando pasa algo.'],
    ['Plantilla (WhatsApp)', 'Mensaje preaprobado por Meta, obligatorio para escribir fuera de las 24 horas.'],
  ],
};
