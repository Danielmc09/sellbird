# SPEC 07: Guía «cómo funciona»

## Intención
Una pantalla de ayuda, distinta del asistente de arranque, que explique a un principiante qué hace la herramienta,
qué puede hacer hoy (lo que trae Sellbird y lo agregado) y cómo usar cada parte, con ejemplos.

## Contexto
`sellbird/web/guide.js` (contenido, en español), `renderGuide()` en `app.js`, sección `#guide` en `index.html`.
Se abre desde Configuración → Guía y desde Hoy («How it works»).

## Restricciones
Sin cambios de servidor ni de base de datos. Sin consultas `@media` de ventana (solo `@container`). Sin datos reales.
Los nombres de pantallas citados deben ser los que muestra el menú en español.

## Ejecución
Cada tema trae: qué es, pasos, ejemplo, qué esperar y un botón a una pantalla real. Al final: lo que no hace,
problemas comunes y glosario.

## Evals
`tests/test_guide.py`: ciclo de 7 pasos, 20 o más temas completos, cada botón lleva a una pantalla de `SCREENS`, y la
pantalla está conectada en el panel.

## Reparación
Si un botón apunta a una pantalla que ya no existe, el test falla: corrige `go` en `guide.js`.

## Evidencia
Pruebas verdes y captura de la guía en español.
