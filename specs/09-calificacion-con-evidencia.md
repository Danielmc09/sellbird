# SPEC 09 · Calificación por IA basada solo en datos reales del mercado (borrador)

## Intención
Cuando Angel pida «Calificar con IA», la nota y su explicación salen **solo de datos consultados** (Apify, Brave, el sitio web de la empresa, verificadores). La IA no opina sobre lo que «conviene»: resume y puntúa evidencia, y dice «sin datos» cuando falta.

## Contexto
Hoy el Encaje es por reglas (gratis, en vivo) y Claude puntúa personas (1–100) en Scout `_score_contacts`, descartando < 30 sin avisar. La evidencia ya vive en `observations` (con confianza y fuente) y en `enrichment_steps`.

## Restricciones
- Dentro de la suscripción Claude y del tope diario (se cuenta en Uso del modelo). Nada de APIs de pago nuevas.
- Datos de personas: enmascarados en logs (Ley 1581). El prompt recibe solo lo necesario.
- Repo público: pruebas con datos ficticios (example.com).

## Ejecución
1. `evidence.py`: arma por empresa un paquete `[{campo, valor, fuente, fecha, confianza}]` con lo que ya hay (sitio, teléfono, WhatsApp, Instagram, dueño y cargo, correo verificado, señales, reseñas/rating de Maps).
2. Prompt `prompts/grade.md` estricto: «Usa SOLO el paquete. Cada afirmación cita `fuente#n`. Si falta un dato escribe "sin datos". No supongas, no recomiendes, no uses conocimiento general». Salida JSON: `puntaje`, `razones[{texto, fuentes[]}]`, `faltan[]`.
3. Validador en código: rechaza la respuesta si una razón no cita una fuente existente o repite algo que no está en el paquete (comparación de valores). Una reintento; si falla, queda «sin calificar» con motivo.
4. Se guarda en `company_grades` (empresa, puntaje, razones, evidencia usada, modelo, fecha). Reemplaza el descarte silencioso: las personas < 30 pasan a «Descartadas» revisables con su razón.
5. UI en español: botón «Pedir a la IA que califique estas» (estimación de llamadas antes), ficha con razones y enlace a cada fuente.

## Evals
- Una razón sin fuente → rechazada (prueba unitaria con respuesta simulada).
- Dato ausente → «sin datos», nunca un valor inventado.
- Misma evidencia → misma nota ±5 en 3 corridas simuladas.
- Tope diario respetado; sin botón no se llama a Claude.

## Reparación
Si el modelo inventa: endurecer prompt + validador; nunca relajar la regla de fuentes.

## Evidencia
Pruebas verdes, captura de la ficha con razones y fuentes, conteo de llamadas en Uso del modelo.
