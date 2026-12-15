# The enrichment cycle

One cycle, no repeats: each tool completes what the one before it did not find (SPEC 08, `specs/08-ciclo-de-enriquecimiento.md`).

Phase 1 (this one) changes no behaviour. It adds:

- **Completeness (0-100)**: eight facts about each company (website read, phone or WhatsApp, Instagram, a named person, job title, verified email, sector, buying signal). A company is **complete** when the site was read, a person with a job title is known, and there is a verified email or a WhatsApp number. Shown in the Companies list and sheet and in the register CSV.
- **The ledger** (`enrichment_steps`): which tool ran on which company, what it found, what it cost. Brave Search writes to it now; the company sheet shows it under "What was done".
- **A daily limit for paid tools**: `enrichment.max_daily_spend_usd` in the config file (default **0**: free tiers only). Change it in Set up, Apify, Nimbleway, Brave Search ("Daily spending limit"); the panel value wins. 
- `enrichment.avatar_fields` lists what to collect about each company for the customer profile (company size, number of agents, portals, city); phase 4 fills them.

## Free tiers only (phase 2)

With the daily limit at 0, every tool stops when its monthly free allowance is used up, and the panel shows what is left (Set up, Apify, Nimbleway, Brave Search):

- `enrichment.free_monthly_brave_searches` (1000), `free_monthly_nimble_requests` (100), `free_monthly_apify_usd` (5.0). These are assumptions: check each provider's current free plan and edit them. A lower number only makes Sellbird stop sooner.
- Apify: a search whose estimate is above the free dollars left is refused. Nimbleway: no more requests after the monthly number. Brave: no more searches after the monthly number.
- Money is spent only if you raise the daily limit on purpose. Above the allowance Brave counts `brave_cost_per_search_usd` (0.005, an estimate) per search against that limit; Nimbleway is unlimited once the limit is above 0, because its price per request is not tracked.


## Sitios en español y empresas sin sitio web (SPEC 17)

- El buscador de dueños reconoce cargos y frases en español (gerente, propietario/a, dueño/a, fundador/a, representante legal; «fundada por», «dirigida por», «su propietaria,…») y los enlaces «Quiénes somos», «Nuestro equipo», «Nosotros», «Contacto». En sitios con `lang="es"` prueba `/equipo`, `/nuestro-equipo`, `/nosotros`, `/quienes-somos`, `/conocenos` y `/contacto`.
- Con dos apellidos («Carlos Gómez Pérez») se guardan los dos y el correo usa el primero; las tildes pasan a su letra base (`jose.gomez@`). Un nombre compuesto («Ana María Rojas») cuenta un solo apellido.
- Si Brave está configurado, las empresas **sin sitio web** también se buscan por nombre. La persona queda sin correo (no hay dominio): se le escribe por WhatsApp o se le llama.
- Un sitio que no respondió se reintenta a los 3 días; uno leído, a los 90. La búsqueda de dueño repite una empresa sin resultados cada 14 días.
- Hunter: 25 búsquedas de patrón por mes por defecto (`HUNTER_MONTHLY_SEARCHES` en `crm.env`).
