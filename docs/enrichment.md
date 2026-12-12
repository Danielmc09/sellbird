# The enrichment cycle

One cycle, no repeats: each tool completes what the one before it did not find (SPEC 08, `specs/08-ciclo-de-enriquecimiento.md`).

Phase 1 (this one) changes no behaviour. It adds:

- **Completeness (0-100)**: eight facts about each company (website read, phone or WhatsApp, Instagram, a named person, job title, verified email, sector, buying signal). A company is **complete** when the site was read, a person with a job title is known, and there is a verified email or a WhatsApp number. Shown in the Companies list and sheet and in the register CSV.
- **The ledger** (`enrichment_steps`): which tool ran on which company, what it found, what it cost. Brave Search writes to it now; the company sheet shows it under "What was done".
- **A daily limit for paid tools**: `enrichment.max_daily_spend_usd` in the config file (default 2.0 USD). Change it in Set up, Apify, Nimbleway, Brave Search ("Daily spending limit"); the panel value wins. Phase 2 makes the cycle respect it.
- `enrichment.avatar_fields` lists what to collect about each company for the customer profile (company size, number of agents, portals, city); phase 4 fills them.
