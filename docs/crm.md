# Sellbird como CRM multi-proyecto, todo en Docker

En tu máquina solo hace falta Docker. Los comandos se ejecutan en una terminal, dentro de la carpeta del repo.

1. **Claves** (no se versionan): `cp crm.env.example crm.env` y pega en ese archivo
   `APIFY_TOKEN=...` (y `NIMBLE_API_KEY=...` cuando exista el paso de Nimbleway). No las pegues en chats.
2. **Levantar**: `docker compose -f docker-compose.crm.yml up -d --build`
3. **Abrir el dashboard**: `docker compose -f docker-compose.crm.yml exec crm sellbird dashboard --url`
   imprime el enlace privado (`http://127.0.0.1:5555/#token=...`); ábrelo en tu navegador.
4. **Configurar un proyecto**: cada proyecto (Quolix, Zenlo, Wazenda...) es una carpeta en `workspaces/`; copia el `icp.example.yaml` del proyecto que vayas a trabajar, por ejemplo `workspaces/quolix/icp.example.yaml`, a la pantalla *Tu empresa* del dashboard
   (o al archivo `sellbird.local.yaml` dentro del volumen).
5. **Descubrir, primero sin gastar**:
   ```
   docker compose -f docker-compose.crm.yml exec crm sellbird discover --provider apify_maps --estimate
   docker compose -f docker-compose.crm.yml exec crm sellbird discover --provider apify_maps --max-spend 1.00
   ```
   Las empresas aparecen en el dashboard (Personas / Empresas).
6. **Apagar**: `docker compose -f docker-compose.crm.yml down` (los datos quedan en el volumen `crm-home`).

7. **Conectar Claude (el cerebro)**, una sola vez: `docker compose -f docker-compose.crm.yml exec -it crm claude`
   abre el inicio de sesión; abre el enlace que muestra en tu navegador, inicia sesión con tu cuenta
   de Claude (plan Max) y pega el código. La sesión queda en el volumen `crm-home`.
   Verifica con `docker compose -f docker-compose.crm.yml exec crm sellbird status --check`.

Notas: la imagen no incluye Playwright ni navegadores (LinkedIn queda desactivado). Con `NIMBLE_API_KEY`
en `crm.env`, los sitios que bloquean a Sellbird se leen a través de Nimbleway; sin la clave, nada cambia.
