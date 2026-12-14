# SPEC 14 — Navegación guiada y «Enviar mensaje» en tres pasos

Estado: implementada en un PR acumulado. Origen: el video de la prueba guiada (14 de diciembre) y lo que pidió Angel: «muy paso a paso, muy guiado, demasiado fácil», para un core pensado para EE. UU. que ajustamos a LATAM empezando por Colombia.

## Intención

Que nadie se pierda: siempre hay cómo volver, y enviar un mensaje a una persona se hace en tres pasos claros.

## Qué cambia (todo aditivo, mismo estilo de «Ajustes del Sistema»)

1. **Guía**: botón «← Anterior» y «Siguiente →»; los nueve números son botones (los alcanzados); un paso saltado se muestra como «saltado» (no como hecho), se puede reabrir con «Hacer este paso ahora» (`POST /api/journey/unskip`); botón flotante «Guía paso a paso · Paso X de 9» en cualquier pantalla hasta terminar.
2. **Una sola lista de 9 pasos** (ya unificada en SPEC 13) y sin el texto de `python3 -m venv`: dentro de Docker el aviso de instalación se da por hecho y dice cómo reconstruir con Docker.
3. **Buzón en Docker**: `FileSecretBackend` guarda las contraseñas cifradas (Fernet) en `data/secrets.enc` cuando no hay llavero. La clave sale de `SELLBIRD_SECRET_KEY` (recomendado, en `crm.env`) o de `data/secrets.key` (modo 600). Nada en el repositorio, nada en claro. Un hogar con su propio backend o alojado nunca usa el archivo.
4. **Textos y valores**: «Tu empresa» no muestra 10-200 employees / United States (plantilla de EE. UU.); muestra campos vacíos con ejemplos de Colombia.
5. **Verdad en los datos**: «Sitios leídos» cuenta solo sitios con una observación de perfil, no intentos; un intento sin lectura dice «No se pudo leer el sitio web». Si Apify no responde, el mensaje habla de conexión, no de la clave (`apifyWhy`).
6. **Personas**: «‹ Volver a Personas» dentro de la ficha; el menú «Personas» (y cualquier lugar del menú) vuelve siempre a su primera vista, y una persona abierta nunca es a donde regresa el menú.
7. **Enviar mensaje** (botón azul de la ficha): 1 Revisar (datos, estado del correo, avisos de «no contactar»), 2 Elegir canal (Correo / WhatsApp, deshabilitado con el motivo), 3 Enviar:
   - WhatsApp: mensaje redactado y editable, «1 · Abrir WhatsApp» (`wa.me`) y «2 · Ya lo envié». Lo envía la persona, nunca Sellbird.
   - Correo: si hay borrador, asunto y mensaje editables y «Aprobar y enviar» (usa `/api/outbox/{id}/edit` y `/approve`; sale en el próximo ciclo, con límite diario y horas tranquilas). Si no hay borrador: «Abrir mi correo» (`mailto:`) y «Ya lo envié yo».
   - Una persona que pidió no ser contactada bloquea el paso 1.

## Restricciones

Ninguna pantalla se rediseña; se conserva todo lo de Sellbird. Sin secretos en el repo. No hay envío automático nuevo: aprobar sigue siendo un clic de la persona.

## Pruebas

`test_guided_navigation` (saltar/reabrir, guía con Anterior, menú que reinicia, volver en la ficha, tres pasos, `apifyWhy`, sitios intentados vs. leídos), `test_secrets_file` (cifrado, clave por variable, respaldo sin llavero), `test_spanish_coverage` (sin inglés nuevo).

## Evidencia

Capturas del flujo en el PR; la suite completa pasa (salvo `test_navigate::test_card_clicks_are_rate_limited`, que depende del reloj y falla solo con la máquina muy cargada).
