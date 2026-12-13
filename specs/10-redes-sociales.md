# SPEC 10 · Conectar redes sociales: métricas y mensajes de avatares (borrador)

## Intención
Ver métricas de nuestras cuentas (Instagram, Facebook, LinkedIn) dentro del CRM y recibir/contestar los mensajes directos de avatares que lleguen por esas redes, con aprobación humana, sin scraping.

## Contexto
Sellbird no publica ni guarda logins sociales; solo guías y borradores. Angel es Meta Partner (ya planeada WhatsApp por Meta Cloud API, fase 6). Mismo patrón: webhooks + FastAPI pequeña.

## Restricciones
- Solo APIs oficiales y cuentas propias con consentimiento. Prohibido scraping de perfiles (términos de LinkedIn/Meta).
- Tokens solo en `.env`/volumen del emprendimiento; una instancia por emprendimiento, nunca mezclar.
- Responder solo dentro de la ventana permitida (Meta: 24 h tras el último mensaje del usuario); nada de mensajes fríos por DM.
- Cada respuesta pasa por «Esperan por ti» (aprobación), salvo regla explícita de Angel.
- Ley 1581: guardar origen, fecha y baja; enmascarar en logs.

## Ejecución (por fases)
1. **Meta (Instagram + Facebook Messenger)**: app en Meta for Developers, permisos `instagram_manage_messages`, `instagram_manage_insights`, `pages_messaging`, `pages_read_engagement`; requiere revisión de app (Angel ya es partner, se reutiliza). Webhook `/webhooks/meta` con verificación de firma.
2. **Entrada de mensajes**: cada DM entrante crea/une una persona (fuente «instagram»/«facebook»), aparece en Respuestas con borrador de la IA basado solo en datos conocidos (SPEC 09) y va a aprobación.
3. **Métricas**: tarea por lotes diaria que lee insights (alcance, seguidores, interacciones, mensajes) a una tabla `social_metrics`; pantalla en Seguimiento.
4. **LinkedIn (aplazado)**: API pública de la página de empresa solo permite métricas/publicaciones con producto aprobado; mensajes directos no están disponibles para terceros. Se evalúa después.
5. WhatsApp usa el mismo hilo de Respuestas (fase 6 del plan).

## Evals
Firma de webhook inválida → 401. Mensaje fuera de ventana → no se envía. Sin permiso → mensaje claro en español. Token nunca aparece en logs.

## Reparación
Si Meta rechaza la revisión: quedar en solo métricas y responder manualmente desde el panel nativo.

## Evidencia
Prueba con payload simulado de Meta, captura de Respuestas con un DM de ejemplo y de métricas.

## Pendiente de Angel
Qué cuentas (por emprendimiento), si quiere respuesta automática dentro de la ventana o siempre con aprobación.
