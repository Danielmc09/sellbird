# SPEC 11 · Métricas del CRM (borrador)

## Intención
Responder con datos propios: ¿cuántas personas entran, cuántas responden, cuánto cuesta cada lead y qué canal rinde? Por emprendimiento (su propio panel) y por canal y avatar.

## Contexto
Existen Resumen, Calendario y Uso del modelo en Seguimiento; eventos (`events`), etapas de persona, `usage_events` y `enrichment_steps` (costos). Falta el embudo y el costo por lead.

## Restricciones
Solo datos que ya guardamos; sin servicios nuevos. Cada instancia mide solo su proyecto. Números en español, con la fórmula visible.

## Ejecución
1. `metrics.py` con consultas SQL: embudo (encontradas → completas → contactadas → respondieron → reunión → ganadas), tasas entre etapas, tiempo medio a la primera respuesta.
2. Costo: suma de `enrichment_steps.cost_usd` + gasto Apify/Nimble por empresa; costo por lead (respondió) y por reunión. Claude va aparte (cuota, no dinero).
3. Cortes: canal (correo, WhatsApp, redes, llamada), avatar A1–A4, campaña, semana.
4. Pantalla «Embudo» en Seguimiento y tarjeta en Hoy; exportar CSV.
5. Si hay HubSpot (SPEC 03), mismas etapas para evitar dos verdades.

## Evals
Con datos ficticios fijos, cada cifra coincide con el cálculo a mano; etapas sin datos muestran «sin datos», no 0 %.

## Reparación
Si una cifra no cuadra con la lista de Personas, se corrige la consulta, no el texto.

## Evidencia
Pruebas con base de ejemplo y captura de la pantalla.
