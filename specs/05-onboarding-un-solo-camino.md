# SPEC 05: Onboarding de un solo camino

## Intención
Que quien abre el dashboard por primera vez llegue a su primera captura de datos **sin salir de Hoy**
y sin entender Sellbird antes: un camino, un paso a la vez, cada paso con su porqué y su formulario.

## Contexto
- Hoy mostraba dos listas a la vez ("Tu ruta" de 7 pasos y "Termina la configuración" de 9), cada
  paso mandaba a otra pantalla, y parte del texto seguía en inglés.
- Una base nueva fallaba en la primera carga ("duplicate column name: email_status") porque la
  página lanza varias peticiones a la vez y cada una migraba la base.

## Restricciones
- Las de SPEC 04: Docker, sin secretos en chats ni repo, JS/CSS planos, sin pantallas nuevas.
- Las claves se guardan por `/api/settings/env` y nunca se vuelven a mostrar.
- Nada se envía a nadie en este camino; la captura tiene tope de gasto (1 USD) y es de 20 lugares.

## Ejecución
1. `init_db` migra de a una conexión (candado por archivo) y tolera a otro proceso que migre primero.
2. `/api/journey` añade `help` a cada paso: qué es y qué hacer, en palabras simples.
3. En Hoy, el paso actual se abre en el sitio:
   - **Conectar herramientas:** campos de token de Apify y clave de Nimbleway (opcional), "Guardar y continuar", enlace a dónde sacar el token.
   - **Buscar empresas:** país (Colombia por defecto), ciudad, costo estimado, "Buscar 20 negocios (prueba)"; aplica el mercado, lanza `apify_maps` con tope de 1 USD y avisa mientras corre.
   - Los demás pasos: explicación + botón a su pantalla.
3b. **Guía a pantalla completa** (ronda 2): se abre sola la primera vez y desde "Abrir la guía" en Hoy. Un paso a la vez con barra de progreso de 7 pasos, y por paso: qué es, por qué importa, qué pasa después y **un solo botón principal**. Los formularios de los pasos 1 y 2 viven ahí; en la tarjeta de Hoy solo queda "Continuar paso a paso". "Más tarde" la cierra y no vuelve a abrirse sola.
4. "Termina la configuración" pasa a "Más configuración (opcional)", plegada.
5. Español: rastreo de las 33 pantallas con un script (textos en inglés pasaron de 963 a 234, casi todo nombres técnicos, código y descripciones de proveedores); `i18n-es-2.js` con menús, títulos, formularios, estados vacíos, permisos, límites, ayuda y señales. Los `placeholder` de campos y los `option` de listas ahora también se traducen.

## Evals
1. Una base nueva sirve 12 `init_db` simultáneos sin error.
2. Cada paso del camino tiene `help` y una línea en `i18n-es.js`.
3. `/api/markets/apply` con una ciudad que no es del país responde 400.
4. Sin claves el paso actual es el 1; al guardar el token, el 2 con el selector de país cargado.
5. Suite completa en verde.

## Reparación
- Si el selector de países sale vacío: el texto dice que no se pudieron cargar; la pantalla
  "Buscar negocios" sigue funcionando.
- Una traducción mala: quitar la línea del diccionario; vuelve a inglés.

## Evidencia
PR con pruebas, suite en verde y capturas de los pasos 1 y 2 en español.
