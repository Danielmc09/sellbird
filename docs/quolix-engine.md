# Motor Quolix: ejecutar en Docker

Todo corre en contenedor; en tu máquina solo necesitas Docker.

1. Clona el repo y entra a la carpeta (`cd sellbird`). Todos los comandos se ejecutan ahí.
2. Crea tu archivo de claves (no se versiona): `cp engine.env.example engine.env` y pega
   `APIFY_TOKEN` y `NIMBLE_API_KEY` editándolo con tu editor. No las pegues en chats.
3. Plan sin gastar créditos:
   `docker compose -f docker-compose.engine.yml run --rm --build ingest --workspace quolix --country CO --city Bogotá --limit 20 --dry-run`
4. Corrida real de 20 lugares:
   `docker compose -f docker-compose.engine.yml run --rm ingest --workspace quolix --country CO --city Bogotá --limit 20`
5. La base queda en el volumen `quolix-data` (`/app/data/quolix.db`). Para sacar una copia:
   `docker run --rm -v sellbird_quolix-data:/data -v "$PWD":/out alpine cp /data/quolix.db /out/`
   (el nombre del volumen lleva como prefijo el de la carpeta; verifica con `docker volume ls`).
