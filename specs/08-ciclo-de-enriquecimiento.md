# SPEC 08 (borrador): Ciclo único de enriquecimiento, sin repetición

## Idea de Angel
Usar todas las herramientas baratas o gratis como UN solo ciclo. Cada empresa pasa por ellas en orden; lo que una no encuentra lo completa la siguiente. Nada se hace dos veces. El fin es reunir la mayor información posible del avatar de cliente y del mercado al que apuntamos.

## Qué existe hoy (y qué falta)
Ya existen las piezas, pero sueltas: Apify (negocios en Google Maps), lectura del sitio (gratis), Nimbleway (sitios que bloquean), búsqueda del dueño en el sitio, Brave (representante legal), patrón de correo, Hunter y verificador.
Falta lo que las une:
- No hay una «ficha» por empresa que diga qué campos ya están y cuáles faltan.
- No se registra qué herramienta se intentó y qué encontró, así que se puede repetir gasto o quedarse en «Sin procesar aún» sin saber por qué.
- Cada paso tiene su propio botón o depende de que el motor corra.

## La cascada (de lo más barato a lo más caro)
| Paso | Herramienta | Llena | Cuándo corre |
|---|---|---|---|
| 0 | Apify Maps | nombre, dirección, teléfono, sitio, calificación, reseñas | al buscar negocios (ya existe) |
| 1 | Lectura propia del sitio (gratis) | correos publicados, WhatsApp, Instagram, formulario, tecnología, señales, personas en la página | siempre que haya sitio |
| 2 | Nimbleway | lo mismo que el paso 1 | solo si el sitio bloquea o viene vacío |
| 3 | Brave Search | persona (representante legal, gerente, propietario) y su fuente | solo si el paso 1 o 2 no nombró a nadie |
| 4 | Correo | publicado, luego patrón del dominio, luego Hunter si hay clave, y se verifica UN candidato | cuando ya hay persona |
| 5 | Canal alternativo | WhatsApp si hay celular | si no hay correo verificado |

## Qué es «completa»
Una empresa está completa cuando tiene: sitio, una persona decisora con cargo, y al menos un canal utilizable (correo verificado o WhatsApp). Mide además una **completitud de 0 a 100%** sobre estos campos: sitio, teléfono/WhatsApp, Instagram, persona, cargo, correo verificado, sector, señales. Los campos propios del avatar (A1 a A4) se agregan cuando Angel los defina.
Una empresa completa sale de la cascada. Una incompleta pasa solo a los pasos que le faltan.

## Reglas para no repetir
- Una tabla `enrichment_steps` (empresa, herramienta, resultado, campos encontrados, costo, fecha).
- Cada herramienta corre una vez por empresa; «sin resultado» no se reintenta hasta cumplir el plazo (Brave 30 días, el resto 90).
- Nada corre si el campo que llenaría ya está lleno.

## Topes de gasto
- Estimación previa antes de pulsar «Enriquecer» (empresas × pasos pendientes).
- Brave: 50 búsquedas al día (ya existe). Apify: tope por búsqueda (ya existe). Nimbleway: contador diario.
- Nuevo: un tope diario total `enrichment.max_daily_spend_usd`; al llegar, la cascada se detiene y avisa.

## Cómo se ve en el panel
- En **Encontrar** una pantalla «Enriquecer»: una fila por paso con cuántas empresas están en cada uno, un botón **«Enriquecer N empresas»** con su estimación y el gasto de hoy.
- En **Personas → Empresas**: una columna «Completitud» en vez de «Sin procesar aún», y el estado dice qué paso falta.
- En la ficha de la empresa: una línea de tiempo «qué herramienta llenó qué y cuándo».

## Cumplimiento (Ley 1581)
Solo datos empresariales públicos (nombre y cargo ligados a una empresa), con la fuente guardada. Los correos no se inventan: patrón y verificación. La baja se respeta siempre.

## Fases (un PR pequeño cada una)
1. Tabla de pasos y ficha con completitud (sin cambiar lo que hace Sellbird).
2. Orquestador único con topes y estimación.
3. Pantalla «Enriquecer» y columna de completitud.
4. Campos del avatar.

## Preguntas para Angel
1. ¿«Completa» = persona + correo verificado o WhatsApp, como propongo?
2. ¿Qué tope diario de gasto en dólares quieres para toda la cascada?
3. ¿Qué datos del avatar quieres reunir además (tamaño, número de agentes, portales donde publica, ciudad)?
