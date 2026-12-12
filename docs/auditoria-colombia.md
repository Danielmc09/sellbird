# Auditoría para Colombia: ¿sirve cada función y cómo la mejoramos?

Alcance: cada función de Sellbird (lo que venía) y lo que agregamos (Apify, Nimbleway, mercados, correo fácil,
WhatsApp, HubSpot), mirada desde Colombia con inmobiliarias pequeñas y medianas como cliente de Quolix.
Está hecha leyendo el código y la configuración de `markets/co.yaml`; no se probó con envíos reales.
**No es asesoría legal:** todo lo marcado con ⚖ debe revisarlo tu abogado.

Leyenda: ✅ sirve tal cual · 🟡 sirve con ajuste · ❌ falta · P1 = antes de contactar a nadie, P2 = pronto, P3 = después.
«Visual» = cambia cómo se ve o se explica, no lo que hace. «Comportamiento» = cambia lo que Sellbird hace: **solo propuesta, tú decides**.

## 1. Resumen en cinco líneas

1. **Encontrar y calificar negocios sirve muy bien en Colombia** (Apify Google Maps, teléfonos +57 con indicativos 601/602/604/605/606/607, número de WhatsApp leído del sitio).
2. **El flujo guiado es solo de correo.** En Colombia las inmobiliarias se contactan sobre todo por WhatsApp; hoy WhatsApp existe, pero solo para quien ya dio su sí o escribió primero.
3. **Falta el calendario colombiano:** festivos, sábados y horas de contacto. Hoy el horario es de oficina de lunes a viernes, sin festivos.
4. **Habeas Data está a medias:** hay línea de origen y de baja, pero falta el enlace a tu política de tratamiento de datos.
5. **Faltan fuentes locales** (portales Fincaraíz, Metrocuadrado, Ciencuadras; RUES) y el registro manual de contactos para las 30 entrevistas (SPEC 06).

## 2. Función por función

| # | Función | Veredicto | Qué pasa hoy | Mejora propuesta | Prioridad | Tipo |
|---|---|---|---|---|---|---|
| 1 | Mercado Colombia | ✅ | País, 6 ciudades, usted, horario 09:00-18:00, zona America/Bogota (sin horario de verano), regla habeas_data | Agregar Pereira, Manizales, Cúcuta, Santa Marta, Ibagué, Villavicencio y municipios cercanos (Soacha, Chía, Envigado…). Opcional: código DANE por ciudad | P2 | Comportamiento (datos del mercado) |
| 2 | Buscar negocios (Apify Maps) | ✅ | Estima costo, tope de gasto, guarda negocios sin sitio web | Mostrar en la pantalla «cuántos de estos tienen WhatsApp» tras la búsqueda | P2 | Visual |
| 3 | Teléfonos | ✅ | Normaliza a +57, distingue móvil y fijo, entiende «03X», 8 dígitos y 7 dígitos con ciudad | Nada. Es de lo mejor ajustado al país | — | — |
| 4 | Lector Nimbleway | ✅ | Opcional, para sitios con JavaScript | Nada | — | — |
| 5 | Señales | 🟡 | Hay «WhatsApp en el sitio», «número de WhatsApp», anuncios Meta/Google, reserva en línea | Señal nueva «publica en portales» (detecta enlaces a Fincaraíz/Metrocuadrado/Ciencuadras en su sitio, sin leer los portales). Aclarar que «anuncios Meta» se detecta por el píxel del sitio, no por la Biblioteca de Anuncios | P2 | Comportamiento |
| 6 | Nota de encaje | ✅ | Explica el porqué de cada nota | Nada | — | — |
| 7 | Redacción en español | 🟡 | Español latino con «usted», máximo 60 palabras | Vocabulario del sector (finca raíz, arriendo, corredor, captación, portales) y ejemplos reales de apertura; probar con 20 correos en Bogotá antes de aprobar más | P1 | Comportamiento (reglas de redacción) |
| 8 | Bandeja de aprobación | ✅ | Todo espera tu OK | Nada. Es la mejor protección | — | — |
| 9 | Correo en frío (SMTP/IMAP) | ✅ | Límite diario, pausas, rebotes, calentamiento | Nada. Recordar buzón en dominio secundario | — | — |
| 10 | Aviso de dirección postal | ❌→✅ | Decía que la ley de EE. UU. (CAN-SPAM) exigía dirección postal aunque el mercado fuera Colombia | **Corregido en este PR:** en mercados cuya regla no la pide, no se pide dirección ni se cita CAN-SPAM | P1 | Visual (texto) |
| 11 | Habeas Data: origen y baja | 🟡 ⚖ | Línea de origen y de baja bajo cada correo; la puerta bloquea si falta el origen; entiende «baja», «no me escriban», «ley 1581» | Enlace a tu **política de tratamiento de datos** en el pie y datos del responsable (nombre, correo para reclamos). Revisar con tu abogado si debes inscribir la base en el RNBD (Superintendencia de Industria y Comercio) | P1 | Comportamiento (pie del correo) |
| 12 | Horario y días de envío | ❌ | Horas tranquilas = fuera de 09:00-18:00 **todos los días**; la ventana por zona horaria del receptor está apagada por defecto; con ella, solo lunes a viernes | Calendario de **festivos de Colombia** (los lunes festivos de la Ley Emiliani y los demás), y sábado de 09:00 a 13:00 como opción, porque las inmobiliarias trabajan sábados. ⚖ La Ley 2300 de 2023 limita horas y días para contactar consumidores (lunes a viernes, sábados hasta media tarde, sin domingos ni festivos); aplica a venta a consumidores, y para empresas conviene que tu abogado confirme, pero respetarla es lo prudente | P1 | Comportamiento |
| 13 | WhatsApp (API Cloud de Meta) | 🟡 | Envía solo a quien dio su sí o escribió primero; fuera de 24 h solo plantillas aprobadas; nada en horas tranquilas; todo con aprobación | Correcto y prudente para Meta y Habeas Data. Pero **no hay camino de primer contacto por WhatsApp**: ver propuesta A abajo | P1 | Comportamiento |
| 14 | Textos (Twilio/SMS) | 🟡 | Requiere sí registrado y cuenta Twilio | En Colombia el SMS es poco usado por pymes; ocultarlo del camino principal y dejar WhatsApp como único canal de mensajes | P3 | Visual |
| 15 | Respuestas | ✅ | Clasifica en español con modismos colombianos; ante la duda es una baja | Nada | — | — |
| 16 | HubSpot | ✅ | Escribe etapa en una propiedad, no duplica, respeta ediciones de los socios, 8 peticiones por segundo | Confirmar con tus socios qué valores de `hs_lead_status` usan en español | P2 | Comportamiento (configuración) |
| 17 | Leads de formulario / menciones / redes | 🟡 | Funcionan, pero las menciones leen Hacker News, noticias, Reddit y YouTube, poco útil para inmobiliarias colombianas | Dejar menciones como opcional; agregar Instagram/Facebook manualmente no se puede por sus términos | P3 | Visual |
| 18 | Panel en español | ✅ | Revisado pantalla por pantalla | Seguir recibiendo capturas de lo que veas en inglés | — | — |
| 19 | Portales (Fincaraíz, Metrocuadrado, Ciencuadras) | ❌ | No hay conector | ⚖ Antes de leerlos, revisar sus términos de uso. Alternativa sin riesgo: señal «publica en portales» (fila 5) y buscar en Google Maps | P2 | Comportamiento |
| 20 | RUES (registro mercantil) | ❌ | No existe | Serviría para NIT y representante legal. ⚖ Revisar términos y tratamiento de datos antes de automatizarlo; manual primero | P3 | Comportamiento |
| 21 | Registro manual de contactos y fuentes (entrevistas) | ❌ | `sellbird import` carga CSV y cada persona tiene «fuente», pero no hay metas por avatar A1-A4 ni registro de llamadas | SPEC 06; bloqueada hasta que me digas qué es cada avatar | P1 | Comportamiento |

## 3. Propuestas de mayor valor

**A. Camino por canal (correo y WhatsApp lado a lado).** Hoy «Tu camino» tiene siete pasos que terminan en correo. Propuesta: después de «Revisar», un paso «Elegir canal» que muestre, por persona, lo que Sellbird encontró: correo verificado, WhatsApp detectado, solo teléfono fijo. Para el primer contacto por WhatsApp (que Meta y Habeas Data no permiten automatizar en frío sin consentimiento) la acción sería **«Escribir por WhatsApp»**: abre `wa.me` con el mensaje ya redactado para que **una persona lo envíe a mano**, y Sellbird lo registra. Los seguimientos automáticos por la API solo quedan para quien responda.
*Tipo: comportamiento + visual. Prioridad P1. Necesita tu aprobación.*

**B. Estado claro por persona.** Cinta de estados en la ficha y la lista: Encontrada → Calificada → Mensaje listo → Aprobado → Enviado → Respondió → Reunión. Ya existen los datos; solo se muestran mejor.
*Visual. P2.*

**C. Tarjeta «Listo para Colombia» en Hoy.** Cuatro casillas con estado y un botón para arreglar cada una: mercado aplicado, línea de origen y baja, política de datos, horario y festivos. Hoy esa información sale en avisos sueltos.
*Visual (usa datos que ya existen). P2.*

**D. Guía con enlaces por pantalla.** Hecho en este PR (ver abajo).

## 4. Qué entra en este PR y qué no

Entra (no cambia lo que Sellbird envía):
- Guía ampliada: sección **Pantalla por pantalla** con cada botón y su explicación, y botón «Abrir» a esa funcionalidad; en cada pantalla, el enlace **«Ayuda de esta pantalla»**.
- Corrección del aviso de dirección postal / CAN-SPAM para mercados que no lo exigen (fila 10), con pruebas.

Queda como propuesta para que valides: filas 1, 5, 7, 11, 12, 13, 16, 19, 20, 21 y las propuestas A, B y C.

## 5. Lo que necesito de ti

1. ¿Apruebas empezar por **festivos y sábados** (fila 12) y **política de datos en el pie** (fila 11)? Son lo más urgente antes de enviar.
2. ¿Quieres el **camino por canal** (propuesta A) con envío manual por WhatsApp para el primer contacto?
3. Las respuestas pendientes de SPEC 06: qué es cada avatar A1-A4, si los contactos manuales viven en este CRM o solo en HubSpot, y cuántas semanas tienen para las 30 entrevistas.
