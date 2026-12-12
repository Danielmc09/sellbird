# SPEC 06 (borrador): Fuentes de contactos, metas y registro para las 30 entrevistas

Estado: **fases 1 y 2 implementadas** (avatar, «referido por», registro manual de contactos, avance por avatar con metas repartidas por igual); pendientes las fases 3 (metas semanales) y 4 (guiones). Los avatares A1 a A4 no tienen descripción hasta que Angel la dicte: se editan en `interviews:` de la configuración. Nace de las notas de su socio
(`validacion/Entrevistas/Fuentes de contactos`, que este repo no puede leer: pendiente confirmar el texto de los avatares A1 a A4).

## Lo que pide el socio y lo que Sellbird ya cubre
| Necesidad | Hoy en Sellbird/CRM | Falta |
|---|---|---|
| Lista de 50 prospectos y de dónde sale cada nombre | Apify Maps encuentra inmobiliarias con su origen (`Found via`), `sellbird import` trae listas propias, `lead_add` agrega a mano | Un campo **avatar** (A1..A4) y **fuente** (Maps, referido, grupo de Facebook, en persona) por persona |
| Cuántos contactar (100 a 150 para 30 entrevistas) | Límite diario de envíos, no hay meta | **Meta por avatar y por semana** con barra de avance en Hoy (contactados / meta) |
| Registro: a quién, cuándo, si respondió, si aceptó la cita | Correo: bandeja, respuestas y etapas (`new → talking → meeting_booked`). WhatsApp Meta: bandeja propia | **Contactos manuales**: LinkedIn, llamada, WhatsApp personal, en persona y referidos no pasan por Sellbird; hay que anotarlos con un clic (canal, fecha, resultado) |
| Respuestas tipo ("ahora no puedo", "mándeme información", recepcionista) | El Handler clasifica respuestas de correo/WhatsApp | Guion por avatar y canal en `skills/` para el redactor y para tu consulta |
| Entrevista ≠ venta (A2: no mezclar con el comprador misterioso) | Un proyecto = un mercado | Un **workspace "validación"** con `goal: entrevista` que cambia el texto de la oferta a "20 minutos para conversar", sin pitch |

## Propuesta por fases (cada una un PR pequeño)
1. **Avatar, fuente y objetivo** en People: columnas y filtros; importación con esas columnas; workspace `validacion` con oferta de entrevista.
2. **Registro manual de contactos** en la ficha de la persona: botón "Anoté un contacto" (canal, resultado: sin respuesta / respondió / aceptó cita / rechazó) que alimenta las mismas etapas y la bandeja de seguimiento.
3. **Metas semanales** por avatar y canal, con avance en Hoy y alerta si el ritmo no alcanza para 30 entrevistas.
4. **Guiones por avatar/canal** (A1 a A4) en `skills/validacion_*.md`, escritos con Angel.

## Preguntas que bloquean la fase 1
- ¿Qué es cada avatar (A1 a A4) en una línea, y en qué país/ciudad está cada uno?
- ¿Los contactos fuera de correo/WhatsApp Meta (LinkedIn, llamada, en persona) deben vivir en este CRM o solo en HubSpot?
- ¿La meta es 30 entrevistas en cuántas semanas?

## Evals (borrador)
1. Cada persona importada conserva avatar y fuente; el registro por fuente suma el total.
2. Un contacto manual con "aceptó cita" mueve la persona a `meeting_booked` y detiene sus seguimientos.
3. La barra de meta cuenta solo contactos reales, nunca borradores.

## Reparación
Los campos nuevos son opcionales: quitarlos no afecta el envío ni las bajas.

## Evidencia
Por fase: PR con pruebas, suite en verde y captura en español.
