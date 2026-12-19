# SPEC 17 — Captura de leads para LATAM y filtro de ubicación

Estado: en implementación, en un PR acumulado. Origen: revisión del código del 15 de diciembre (`auditoria/revision-codigo-2026-12-15.md`) y `auditoria/flujo-captura-leads.md`. Incluye el PR 52 (cargos en femenino).

## Intención

Que Sellbird capture leads en español como lo hace en inglés: que encuentre al dueño en sitios en español, que arme bien su correo y que el filtro de ubicación deje elegir país, departamento/estado y ciudad, con el mismo conteo en todas las pantallas.

## Qué se corrige

### A. Dueño en sitios en español (`collectors/people.py`, `collectors/profile.py`)
1. Cargos: `gerente`, `gerente general`, `propietario/a`, `dueño/a`, `fundador/a`, `cofundador/a`, `representante legal`, `presidente/a`, `socio/a`, `director/a`, `administrador/a`, `asesor/a`, `jefe/a` cuentan como cargos. Propietario, dueño, fundador, representante legal y gerente general cuentan como dueño; `subgerente`, `asistente`, `auxiliar`, `adjunto/a`, `vicepresidente/a` no. «Ex», «anterior», «fallecido» descartan.
2. Frases: «fundada por», «creada por», «dirigida por», «a cargo de», «propiedad de», «su propietaria, …», «… es el gerente/propietario/fundador de …».
3. Enlaces del menú y rutas de respaldo: `quienes-somos`, `nosotros`, `equipo`, `nuestro-equipo`, `conocenos`, `contacto`, `empresa`, `quienes_somos`, `acerca-de`, `historia`, `directivos`, `asesores`.
4. Apellidos: un nombre con dos apellidos («Carlos Gómez Pérez») conserva los dos; el correo usa el primero (`carlos.gomez@`). «Ana María Rojas» sigue siendo nombre compuesto + un apellido.

### B. Correo (`integrations/email_finder.py`)
5. `build_email` pasa «é, ñ, ü» a «e, n, u» antes de limpiar (`José Gómez` → `jose.gomez@`, no `jos.gmez@`), y con apellido doble usa solo el primero.

### C. Brave (`collectors/brave.py`, `agents/scout.py`)
6. Busca dueño también en empresas sin sitio web (sin dominio): se guarda la persona sin correo, para WhatsApp y llamada. No cuenta contra «correo por verificar».
7. No acepta como persona un texto que sea el nombre de la empresa («Inmobiliaria Andina SAS» no es una persona).

### D. Filtro de ubicación (`markets.py`, `markets/*.yaml`, `/api/markets*`, panel)
8. Cada mercado trae `regions`: departamento/estado/provincia → ciudades, y `region_label` (Departamento, Estado, Provincia, Región…). `cities` sigue siendo el valor por defecto.
9. Se puede elegir **país**, **departamento/estado**, **ciudad** o combinaciones: solo departamento = todas sus ciudades; solo ciudad = esa ciudad; ambas = la unión; ninguna = las ciudades principales del país. Además, una **otra ciudad** escrita a mano (validada: letras, máx. 60).
10. Un único cálculo (`markets.resolve_places`) da la lista de lugares; el conteo y el costo que se ven al filtrar, el que muestra Encontrar y lo que realmente se busca salen de ahí. Endpoint nuevo `POST /api/markets/places`; `POST /api/markets/apply` acepta `regions`, `cities` y `extra` y devuelve `places`.
11. El mismo selector se usa en el paso «Buscar» de Hoy y en Encontrar.
12. Más de 60 lugares se rechaza con un mensaje claro (cada lugar es una búsqueda de pago).

### E. Otros
13. El token de Apify se comprueba al guardarlo (llamada gratis a `/v2/users/me`); si no hay red se guarda y se avisa «no pude comprobarlo».
14. Un sitio que no responde dice «el sitio no respondió», no «0 observaciones».
15. Persona agregada a mano queda enlazada a la empresa si el correo o la web coinciden con un dominio conocido.
16. Contadores: un solo texto con «sin sitio web», «sitio no respondió» y «por buscar dueño». `stale_days` de la búsqueda de personas sube a 14 días.
17. Hunter: valor por defecto documentado como 25 búsquedas/mes y se muestra en Configuración.
18. Textos en inglés restantes con su línea en español.

## Qué no cambia
Ninguna pantalla se rediseña; no se quita nada de Sellbird; ningún secreto ni dato real en pruebas (solo EmpresaA, EmpresaB, `example.com`). Cada emprendimiento sigue siendo su propio panel.

## Pruebas
`test_people_es.py`, `test_email_accents.py`, `test_brave_nodomain.py`, `test_markets_regions.py`, `test_discover_estimate_matches_filter`, `test_apify_token_check`, `test_journey` (conteos), `test_spanish_coverage`.

## No validado desde el entorno de desarrollo
Apify real, Brave real, verificadores de correo (Reoon/ZeroBounce/Hunter) y sitios reales: el entorno no tiene esas claves ni salida a esos servicios. Se prueba con HTML ficticio y proveedores simulados.
