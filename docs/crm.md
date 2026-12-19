# Sellbird como CRM multi-proyecto, todo en Docker

En tu máquina solo hace falta Docker. Los comandos se ejecutan en una terminal, dentro de la carpeta del repo.

1. **Claves** (no se versionan): `cp crm.env.example crm.env` y pega en ese archivo
   `APIFY_TOKEN=...` (y `NIMBLE_API_KEY=...` cuando exista el paso de Nimbleway). No las pegues en chats.
2. **Levantar**: `docker compose -f docker-compose.crm.yml up -d --build`
3. **Abrir el dashboard**: `docker compose -f docker-compose.crm.yml exec crm sellbird dashboard --url`
   imprime el enlace privado (`http://127.0.0.1:5555/#token=...`); ábrelo en tu navegador.
4. **Elegir el proyecto** (cada proyecto es una carpeta en `workspaces/`):
   `docker compose -f docker-compose.crm.yml exec crm sellbird workspace list` y
   `docker compose -f docker-compose.crm.yml exec crm sellbird workspace apply quolix`.
   Carga la búsqueda del proyecto (industrias, variantes y zonas) en la configuración de Sellbird y deja una copia `.bak`.
   Nunca toca el envío de correos ni las bajas.
5. **Descubrir, primero sin gastar** (una zona y 20 lugares por búsqueda para la primera prueba):
   ```
   docker compose -f docker-compose.crm.yml exec crm sellbird discover --provider apify_maps --estimate --city "Chapinero, Bogotá" --limit 20
   docker compose -f docker-compose.crm.yml exec crm sellbird discover --provider apify_maps --max-spend 1.00 --city "Chapinero, Bogotá" --limit 20
   ```
   Las empresas aparecen en el dashboard (Personas / Empresas). Sin `--city` usa todas las zonas del proyecto.
6. **Volver a leer empresas ya encontradas, sin pagar Apify**: `sellbird signals --confirm free` (activa las señales nuevas de
   WhatsApp, fijo, correo e Instagram) y `sellbird profile --stale-days 0` (relee los sitios; es gratis). Con `NIMBLE_API_KEY`
   en `crm.env`, los sitios que no muestran contactos en su HTML se piden renderizados a Nimbleway. Después, el registro con
   teléfono, tipo, WhatsApp, correos del sitio e Instagram:
   ```
   docker compose -f docker-compose.crm.yml exec crm sellbird companies --out data/exports/registro.csv
   docker compose -f docker-compose.crm.yml exec -T crm cat data/exports/registro.csv > registro.csv
   ```
7. **Apagar**: `docker compose -f docker-compose.crm.yml down` (los datos quedan en el volumen `crm-home`).

8. **Conectar Claude (el cerebro)**, una sola vez: `docker compose -f docker-compose.crm.yml exec -it crm claude`
   abre el inicio de sesión; abre el enlace que muestra en tu navegador, inicia sesión con tu cuenta
   de Claude (plan Max) y pega el código. La sesión queda en el volumen `crm-home`.
   Verifica con `docker compose -f docker-compose.crm.yml exec crm sellbird status --check`.

Notas: la imagen no incluye Playwright ni navegadores (LinkedIn queda desactivado). Con `NIMBLE_API_KEY`
en `crm.env`, los sitios que bloquean a Sellbird se leen a través de Nimbleway; sin la clave, nada cambia.


## Limpiar empresas que ya no cumplen los filtros

Los filtros (portales, franquicias, `exclude_domains`, `exclude_names`) solo aplican a
empresas nuevas. Para aplicarlos a las que ya tienes:

```bash
# 1. Ver qué se quitaría (no cambia nada)
docker compose -f docker-compose.crm.yml exec crm sellbird companies prune
# 2. Hacerlo de verdad
docker compose -f docker-compose.crm.yml exec crm sellbird companies prune --apply
```

Añade `--domain ejemplo.com` o `--name "Marca"` (repetibles) para excluir otras a mano.
Las empresas sin contactos se borran; las que ya tienen contactos se conservan y su
dominio queda suprimido (no se les escribe).


## Qué hace cada herramienta

| Herramienta | Para qué | Clave en `crm.env` |
|---|---|---|
| **Sellbird** | Lee cada web, califica el encaje, busca y verifica correos, escribe borradores y espera tu aprobación | (ninguna; usa tu Claude) |
| **Apify** | Encuentra los negocios en Google Maps (nombre, teléfono, web, valoración) | `APIFY_TOKEN` |
| **Nimbleway** | Lee webs que bloquean a Sellbird o que cargan sus contactos con JavaScript | `NIMBLE_API_KEY` |

Ver el estado y el uso: `docker compose -f docker-compose.crm.yml exec crm sellbird tools`,
o en el dashboard: Set up → Sending and keys → *Data tools* (ahí también puedes pegar las claves).

Modo de Nimbleway (`icp.page_reader` en el workspace): `fallback` solo cuando un sitio bloquea;
`always` además lee la página principal de **cada** empresa (una petición por empresa; gasta
los 100 pedidos gratis al mes, por eso el workspace de Quolix usa `fallback`). Se aplica con `sellbird workspace apply quolix` y se nota
la próxima vez que se leen los sitios (`sellbird profile --stale-days 0`).


## Elegir el mercado (país)

Cada país es un archivo en `markets/` (ciudades, términos de búsqueda locales, idioma, zona
horaria, horario y la norma aplicable). Para ver los disponibles con su costo estimado de Apify:

```bash
docker compose -f docker-compose.crm.yml exec crm sellbird market list
docker compose -f docker-compose.crm.yml exec crm sellbird market apply mx
# solo algunas ciudades:
docker compose -f docker-compose.crm.yml exec crm sellbird market apply co --city "Bogotá;Cali"
```

También en el dashboard: Encontrar → Buscar negocios → tarjeta **Mercado**. Aplicar un mercado
reemplaza las ciudades y los términos de búsqueda, fija el país de Apify y de los teléfonos, y el
idioma; no toca la lista de no contactar. Colombia además fija la **ventana de envío**: correo en frío de lunes a viernes 09:00-18:00, sábados hasta la 1 p. m. y sin festivos (los calcula Sellbird según la Ley Emiliani, sin listas por año); los demás mercados no cambian el envío. Para un país nuevo, copia `markets/co.yaml`
a `markets/<codigo>.yaml`, cambia los datos y reconstruye la imagen. Las normas (`notes`) son un
recordatorio, no asesoría legal: revísalas con tu abogado.


## Conectar el correo (sin Google Cloud)

Configuración → Envío y claves → **Buzón SMTP + IMAP**: elige tu proveedor (Gmail/Workspace,
Zoho, Fastmail, Yahoo), pega tu correo y una **contraseña de aplicación** (el texto de ayuda dice dónde
crearla) y pulsa **Probar conexión**. No envía nada: solo comprueba el envío (SMTP) y la lectura de
respuestas (IMAP) y te dice qué falla. Cuando salga bien, **Guardar SMTP**. Todo correo sigue esperando tu
aprobación en la bandeja de salida.

**Zoho:** elige «Zoho Mail (personal o gratis)» si tu correo es @zoho.com, o «dominio propio, de pago» si es
tu@tudominio.com (usa smtppro/imappro). Antes activa IMAP en Zoho (Configuración, Cuentas de correo) y crea la
contraseña de aplicación. Envía siempre desde la misma dirección con la que entras (o un alias). Zoho limita los
envíos diarios según el plan: revisa el tuyo y deja el tope de Sellbird por debajo. Calienta el buzón y
configura SPF, DKIM y DMARC en el dominio antes de enviar en frío (`sellbird warmup`).


## Redacción y cumplimiento por país

Al aplicar un mercado en español, Sellbird escribe los correos completos en español latino con el trato
del país (usted, tú o vos) y deja las horas tranquilas fuera del horario hábil de ese país. Según la norma
del mercado, Hoy te avisa si falta algo en `compliance:` (en `sellbird.local.yaml`), por ejemplo:

```yaml
compliance:
  source_notice: "Encontré tu correo en el sitio web de tu empresa."
  opt_out_line: "¿No te interesa? Respóndeme y no te escribo más."
```

Además, en Colombia pide `data_policy_line`: quién es el responsable de los datos y el enlace a tu política de tratamiento (el enlace no cuenta contra el límite de un enlace por correo). Esas líneas las pones tú (Sellbird solo las sugiere) y salen debajo de cada correo en frío; la puerta de
envío bloquea un correo si falta la línea de origen. No es asesoría legal: revísalo con tu abogado.


## WhatsApp (API Cloud de Meta)

1. En `crm.env` (o en el dashboard: Configuración → Envío y claves → *WhatsApp*) pon `WHATSAPP_TOKEN` y
   `WHATSAPP_PHONE_NUMBER_ID` (el ID numérico del número, no el teléfono). Pulsa **Probar conexión**: lee el nombre
   del número y no envía nada.
2. Enciende el canal en la configuración (`sellbird.local.yaml`) y registra tus plantillas aprobadas en Meta:

```yaml
whatsapp:
  enabled: true
  templates:
    - name: hola_intro
      language: es
      params: 1
      preview: "Hola {{1}}, vi tu inmobiliaria y ..."
```

3. Reglas que el código aplica siempre: cada mensaje espera tu aprobación (Respuestas → Textos); solo va a quien
   dio su sí o escribió primero; nunca a quien pidió parar ("baja", "STOP"…); nunca en horas tranquilas; y fuera de
   las 24 h desde su último mensaje solo sale una plantilla aprobada. El primer contacto en frío por WhatsApp
   no sale sin un sí registrado (Configuración → Textos y consentimiento, canal WhatsApp).
4. Para recibir respuestas, pon también `WHATSAPP_APP_SECRET` y `WHATSAPP_VERIFY_TOKEN` y levanta el receptor:
   `docker compose -f docker-compose.crm.yml --profile webhook up -d`. Escucha solo en `127.0.0.1:5560`: pon tu propio
   túnel HTTPS delante y dale a Meta `https://tu-dominio/webhooks/whatsapp`. Estado: `sellbird whatsapp status`.

## HubSpot y respuestas

HubSpot es el tablero comercial de tus socios; Sellbird sigue siendo el motor que envía.

1. En HubSpot crea una *app privada* con permisos de lectura y escritura de contactos y pon el token en `crm.env`
   (`HUBSPOT_TOKEN`) o en el dashboard: Configuración → Envío y claves → *HubSpot* (botón **Probar conexión**: solo lee).
2. Activa `hubspot.enabled: true` en la configuración. Cada lead nuevo y cada cambio de etapa escribe **una** propiedad del
   contacto (`hs_lead_status`; se cambia con `hubspot.stage_property` y `hubspot.stage_map`). Si el contacto ya existe se
   actualiza, si no se crea; nunca se duplica. Máximo 8 peticiones por segundo, con reintento ante un 429.
3. **Edición manual:** antes de enviar, Sellbird lee de HubSpot a quien tenga un correo en cola. Si un socio movió el trato a
   un valor de `hubspot.stop_values` (por defecto `OPEN_DEAL`, `UNQUALIFIED`, `BAD_TIMING`, `DEMO_AGENDADA`, `CUSTOMER`) y
   no fue Sellbird quien lo escribió, esa persona deja de recibir correos. Con el webhook de HubSpot pasa en tiempo real.
4. **Respuestas:** una respuesta por WhatsApp (o por correo, vía `POST /webhooks/email-reply` firmado con
   `INTAKE_WEBHOOK_SECRET`) se clasifica con reglas de palabras (modismos colombianos incluidos) en `INTERESTED`,
   `OBJECTION`, `REFERRAL` u `OPT_OUT`. Ante la duda es una baja. La baja bloquea correo y número; las demás pausan los
   seguimientos y abren una tarea en **Respuestas**. Solo se guarda el significado, nunca el texto.
5. Webhooks entrantes: `docker compose -f docker-compose.crm.yml --profile webhook up -d` expone (solo en 127.0.0.1:5560, tú
   pones el HTTPS) `/webhooks/whatsapp`, `/webhooks/hubspot` y `/webhooks/email-reply`. Todos exigen firma válida y responden
   401/403 sin escribir nada si falta. En HubSpot pon `HUBSPOT_APP_SECRET` y `HUBSPOT_WEBHOOK_URL` (la URL pública que diste).

Comandos: `sellbird hubspot status` y `sellbird hubspot sync` (una pasada ahora).


## Entrevistas de validación (avatares, referidos y contactos a mano)

Para las ~30 entrevistas, Sellbird guarda contactos que no pasan por su envío (WhatsApp personal, llamada, LinkedIn, en persona, referidos). No envía nada.

- **Agregar una persona a mano:** Personas → «Agregar una persona a mano»: nombre y un teléfono, correo o LinkedIn; avatar y «Referido por» son opcionales. Si ya existía (mismo correo o teléfono), solo se actualizan las etiquetas.
- **Anotar un contacto:** en la ficha de la persona, «Entrevista» → canal y qué pasó (sin respuesta, respondió, aceptó una reunión, rechazó). «Aceptó» agenda la reunión y detiene los seguimientos; «Rechazó» pasa a «Perdida» y los detiene.
- **Avance por avatar:** arriba de Personas. Cuenta solo contactos reales (correos enviados por Sellbird y contactos anotados). Aparece al activar `interviews.enabled` o al poner un avatar a alguien.
- **Metas y avatares** (en `sellbird.local.yaml`; si no pones nada, A1 a A4 sin descripción y las metas se reparten por igual):

```yaml
interviews:
  enabled: true
  interviews_target: 30     # reuniones en total
  contacts_target: 120      # personas a contactar en total (las notas hablan de 100 a 150)
  avatars:
    - {id: A1, name: "...", description: "...", interviews: 10, contacts: 40}
    - {id: A2, name: "..."}
```


## Otro emprendimiento (aislado)

Cada emprendimiento es su propio panel: su base de datos, sus claves y su enlace. Quien tenga acceso
a uno no ve nada de los otros, y no hay selector que los junte. Se logra con **un proyecto de
Docker por emprendimiento** (`-p`): cada uno tiene su propio volumen, claves (`.env` propio) y puerto.

```bash
cp crm.env.example zenlo.env          # las claves de este emprendimiento
CRM_PORT=5565 CRM_WEBHOOK_PORT=5570 CRM_ENV_FILE=zenlo.env \
  docker compose -p zenlo -f docker-compose.crm.yml up -d --build
CRM_PORT=5565 CRM_ENV_FILE=zenlo.env \
  docker compose -p zenlo -f docker-compose.crm.yml exec crm sellbird dashboard --url
```

El primero (Quolix) sigue como siempre en el puerto 5555. Para quitar uno: `docker compose -p zenlo
-f docker-compose.crm.yml down` (con `-v` también borra sus datos). Un socio solo recibe el enlace
de su emprendimiento.
