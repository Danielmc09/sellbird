# Brave Search: who runs this business?

When a company's own website names nobody, Sellbird can ask Brave Search one
question about it and read the snippets that come back.

- **Key:** `BRAVE_API_KEY`, in the dashboard (Set up, Sending and keys, "Brave Search API key")
  or in `.env`. Restart the engine after adding it.
- **Limit:** `brave.max_daily_searches` (default 50) in the config file. One search per
  company, never repeated within 30 days. Set `brave.enabled: false` to turn it off.
- **What it keeps:** a person only when a result names this business and gives that
  person's role in it (legal representative, manager, owner, founder). The person is stored
  with source `brave_search` and the page it came from, as a suggestion.
- **Email:** never invented. It goes through the same address-pattern and verification
  steps as any other contact, and an unverified address is never sent.
- **Privacy (Ley 1581 and similar):** only business information that is already public,
  a name and a role tied to a named company. Personal profiles are not read, nothing is
  searched for an individual, and opt-outs are honoured as always.
