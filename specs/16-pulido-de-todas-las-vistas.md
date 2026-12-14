# SPEC 16 — Pulir todas las vistas, con una prueba por vista

Estado: implementada. Origen: Angel pidió hacer con cada vista lo mismo que con «Enviar mensaje» (SPEC 15): clara, guiada, con salida siempre a la vista, y comprobar con pruebas que cada una funciona.

## Intención

Que ninguna pantalla del panel deje a la persona sin saber dónde está, cómo volver ni qué sigue, y que una prueba abra el panel real y lo demuestre vista por vista.

## Criterio (el mismo para todas las vistas)

1. Título claro y una forma explícita de volver: las pantallas hijas muestran «‹ Volver a Configuración / Hoy / Menciones / Personas».
2. El menú siempre navega: pulsarlo lleva al inicio de su lugar, nunca deja a la persona en la misma vista ni en una ficha abierta.
3. Español completo: ningún trozo en inglés dentro de una frase en español (los conectores entre códigos, los contadores, «Para / se envía», «Creado», la frase de Hoy).
4. Un siguiente paso obvio: los estados vacíos (Empresas, Personas, Tablero, Campañas, Conversaciones) traen un botón que lleva al paso que sigue, no solo un texto.
5. Errores útiles: una persona que no existe dice «No encontramos a esta persona» con «Volver a Personas», en lugar de «El panel no puede conectarse con el servidor».
6. Nada cortado ni tapado: columnas de Personas sin romper palabras, campo de búsqueda que cabe en su tarjeta, el botón flotante de la guía no tapa lo último de la pantalla y en el celular pestañas y filtros se desplazan en vez de salirse.
7. Datos verdaderos: la lista de Personas muestra la empresa también cuando la persona solo tiene el vínculo a su empresa.

## Qué cambia (solo ajustes; mismo estilo «Ajustes del Sistema», se conserva todo lo de Sellbird)

Todo en `sellbird/web` (app.js, app.css, i18n-es-4.js) y una consulta en `GET /api/prospects` (añade el nombre de la empresa). Sin pantallas nuevas, sin envío nuevo.

## Pruebas

`tests/test_views_polish.py`, con el panel real en un navegador, sobre datos ficticios y sobre una base vacía:

- cada vista carga: sección activa, título, sin esqueletos colgados, sin errores de JavaScript, sin botones sin nombre, sin desborde horizontal;
- cada pantalla hija tiene «Volver a …» y vuelve a su pantalla madre;
- desde cada vista, cada botón del menú termina en la pantalla que muestra;
- ninguna frase en español contiene inglés suelto (con datos y vacío);
- la frase de Hoy y los conectores se traducen completos;
- la lista de Personas nombra la empresa;
- persona inexistente: mensaje y salida; estados vacíos: el botón lleva a otra pantalla;
- diez vistas no se desbordan a 390 px de ancho.

## Evidencia

Capturas antes y después de las 34 vistas en el hilo del PR; la suite completa pasa.
