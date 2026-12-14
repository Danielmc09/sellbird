# SPEC 13 — Correcciones de la prueba guiada

Estado: implementada en un PR acumulado. Origen: la prueba de punta a punta del panel (video del 14 de diciembre) y la auditoría de usabilidad del 13.

## Qué se corrige

1. **Buscar 20 negocios siempre responde.** Si la búsqueda no puede empezar (país sin aplicar, panel sin respuesta, búsqueda ya en marcha) o falla a mitad, el motivo sale escrito en la propia página (no solo en un aviso que desaparece) y en español. Un fallo inesperado del servidor ya trae la fuente en su reporte, así que «Última búsqueda» lo muestra.
2. **Enriquecer no miente.** El paso 5 («Completar los datos») solo se marca hecho si al menos un sitio se leyó de verdad (existe una observación de perfil), no por haberlo intentado. Si todos fallaron, el paso sigue abierto y dice por qué; el paso 6 no avanza. El botón Enriquecer distingue «sitios intentados» de «sitios leídos» y avisa en rojo cuando no se leyó ninguno. «Saltar este paso» sigue disponible.
3. **El panel arranca en español.** `/api/ui` devuelve español salvo que alguien haya fijado `writer.language: en` a propósito; sin respuesta del servidor, también español. La elección guardada en el navegador sigue mandando.
4. **Una sola lista de 9 pasos.** «Cómo funciona» usa los mismos nueve nombres, en el mismo orden, que «Tu camino» en Hoy. Una prueba compara las dos listas.
5. **Remitente, correo fácil y qué vendes.**
   - El paso 1 pregunta cuatro cosas: empresa, tu nombre (quien firma), qué vendes y una frase que lo describa. No termina hasta que `product.name` y `product.description` dejan de ser el ejemplo de la plantilla.
   - El paso 8 trae un formulario único: elegir Gmail, Zoho, Fastmail, Yahoo u otro, tu correo, tu nombre y la contraseña de aplicación; «Conectar y probar» usa la ruta existente `/api/inboxes/connect/smtp` y la prueba de acceso (no envía nada). Al conectar, `persona.email` y `persona.name` quedan con esos datos.
   - `persona.email` pasa a ser editable desde el panel, con validación de formato.

## Qué no cambia

Ninguna pantalla se rediseña. Todo es aditivo; la ruta de Gmail con OAuth sigue en Configuración → Buzones.

## Pruebas

`test_journey` (paso 5 con y sin sitios leídos, paso 1 con y sin producto), `test_enrichment_run` (sitios leídos vs. intentados), `test_guide` (misma lista de 9 pasos), `test_dashboard_companies` (idioma por defecto), `test_offer` (correo del remitente).
