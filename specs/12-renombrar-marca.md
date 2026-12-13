# Inventario para renombrar «Sellbird» a una marca propia (sin elegir aún el nombre)

## Dónde aparece hoy (conteos aproximados en el repo)
- Texto «Sellbird»: ~2000 veces en 257 archivos; «sellbird» ~3500 en 321 archivos; `SELLBIRD_*` ~118 en 42 archivos. Restos de «Harvey»: ~265 en 20 archivos (compatibilidad).
- **Paquete Python**: carpeta `sellbird/`, `name = "sellbird"` y comando `sellbird` en `pyproject.toml` (el alias `harvey` ya existe como puente).
- **Interfaz**: `sellbird/web/` (título, logo `sellbird-mark.svg`/`-signature.svg`, textos en `index.html`, `guide.js`, `app.js`, tablas de español `i18n-es*.js`), `docs/brand/*.svg`.
- **Archivos de datos**: `data/sellbird.db`, `sellbird.yaml`, `sellbird.local.yaml` (migración automática existe del tipo harvey→sellbird).
- **Variables de entorno**: `SELLBIRD_HOME`, `_MARKETS`, `_WORKSPACES`, `_WEBHOOK_SECRET`, `_UID/_GID`, etc.
- **Docker**: usuario/grupo `sellbird`, rutas `/app/sellbird`, comandos `exec crm sellbird …` (el compose ya se llama `crm`).
- **Docs, skills, prompts, CI** (`.github/`), pruebas (153 archivos mencionan el nombre), CHANGELOG, licencia/atribución.

## Qué NO se debe cambiar a ciegas
- Créditos y licencia del proyecto original (ethanplusai/sellbird): se conservan como atribución («basado en Sellbird»).
- Datos ya guardados de Angel: la base y los .env siguen leyéndose con los nombres viejos.

## Cómo hacerlo en un solo PR sin romper nada
1. Elegir nombre (`<marca>`), verificar dominio/marca registrada y que el nombre de paquete esté libre.
2. Una constante central `BRAND` (nombre visible, comando, prefijo de variables) y reemplazar textos visibles por ella.
3. Renombrar la carpeta `sellbird/` → `<marca>/` con `git mv` y script de reemplazo en imports, `pyproject`, Dockerfile, CI y pruebas.
4. **Compatibilidad**: el comando `sellbird` queda como alias; `SELLBIRD_*` se sigue leyendo (con aviso) además de `<MARCA>_*`; `data/sellbird.db` se migra o se sigue encontrando como ya se hizo con harvey→sellbird.
5. Logos y colores nuevos en `web/` y `docs/brand/`; guía y textos de español actualizados.
6. Prueba nueva: ninguna cadena visible del panel contiene «Sellbird» salvo la atribución.
7. Suite completa verde y `docker compose up -d --build` probado antes de pedir la fusión.

## Riesgo y esfuerzo
Medio. Lo peligroso es solo el renombre de carpeta e imports (mecánico y verificable por pruebas) y la compatibilidad de datos/variables. Conviene hacerlo con calma después de cerrar los otros PR para no generar conflictos.

## Pendiente de Angel
El nombre elegido, si quiere logo propio y si mantiene la atribución visible en «Acerca de».
