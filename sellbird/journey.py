"""The nine steps of working a market, in order, and which one you are on.

Read only: every step's state comes from numbers Sellbird already keeps. The
current step is the first one not done, so there is never more than one.
"""

from __future__ import annotations

# (id, label, what it is, where it opens, what the button says)
# HELP holds, per step, the plain answer to "what is this and what do I do?".
STEPS = [
    ("name", "Name your company",
     "Sellbird signs every email with it and will not start without it.",
     "company", "Open Your company"),
    ("connect", "Connect your tools",
     "Add your Apify and Nimbleway keys so Sellbird can find and read businesses.",
     "settings", "Open Sending and keys"),
    ("ideal", "Define your ideal customer",
     "Tell Sellbird who you sell to: sector and job titles. Every company's fit score is measured against it.",
     "company", "Open Your company"),
    ("find", "Find companies",
     "Pick the market and run a search. It shows the cost first.",
     "discover", "Find businesses"),
    ("review", "Complete the data",
     "Sellbird reads each website and looks for the owner, a verified email and WhatsApp, using the free tools one after another.",
     "companies", "Open Companies"),
    ("qualify", "Sort by fit",
     "Companies come out sorted by fit score. Start with the best ones; Claude then qualifies each person it finds.",
     "companies", "See the best fit"),
    ("approve", "Approve drafts",
     "Read each email Sellbird wrote, then approve or reject it.",
     "outbox", "Open the Outbox"),
    ("send", "Send",
     "Connect an inbox and let approved emails go out, inside your daily limit.",
     "inboxes", "Open Inboxes"),
    ("replies", "Handle replies",
     "Read the answers and book meetings.",
     "conversations", "Open Replies"),
]

HELP = {
    "name": "Type the name of your company, the one people will see under every email. You only do this once.",
    "ideal": "Open Your company and fill in who you sell to: the sector and the job titles of the person who decides. "
             "Choosing a country under Find businesses fills them in for you.",
    "connect": "Apify is the service that finds businesses on Google Maps. Create a free account, open "
               "Settings, Integrations, copy your API token and paste it here. Nimbleway is optional.",
    "find": "Pick a country and Sellbird searches its cities. The first run is a small test of 20 places "
            "so you can see the data before spending more.",
    "review": "Sellbird reads each website and, if nobody is named there, searches the web for the owner. "
              "Each company shows how complete its file is.",
    "qualify": "The fit score (0 to 100) is a fixed rule: sector, decision maker, reachability and buying signal. "
               "It sorts the list for free. Claude gives a second score to each person it finds, and writes the emails.",
    "approve": "Sellbird writes one email per person. Nothing goes out until you approve it.",
    "send": "Connect the mailbox the emails go out from. Sellbird respects daily limits and opt-outs.",
    "replies": "When someone answers, it shows up here with a suggested reply for you to approve.",
}

WHY = {
    "name": "Without it Sellbird cannot start, so it would stop you later at the Start button.",
    "ideal": "Without it the fit score measures every company against someone else's customer.",
    "connect": "Without this key Sellbird cannot look for businesses for you. It is the only thing you need to start.",
    "find": "This is the raw material: a list of real businesses with phone, website and city.",
    "review": "This is how you check the data is good before spending time or money writing to anyone.",
    "qualify": "So you do not write to everyone: the fit score tells you who is worth contacting first.",
    "approve": "You decide what is said in your name. Nothing goes out until you read it.",
    "send": "This is when approved emails start to go out, a few at a time and within limits.",
    "replies": "This is where conversations and meetings show up.",
}
AFTER = {
    "name": "You move to the next step: connect your tools.",
    "ideal": "You move to the next step: pick a country and city and search for businesses.",
    "connect": "You move to the next step: say who your ideal customer is.",
    "find": "Sellbird searches and reads each website. It takes a few minutes and you move on to step 5 by itself.",
    "review": "You move to sorting: the best fits come first.",
    "qualify": "Sellbird writes one draft per person and leaves them ready for you to approve.",
    "approve": "Approved emails are scheduled; you still need to connect the inbox so they can go out.",
    "send": "Emails go out within your daily limit and stop if someone replies.",
    "replies": "You answer, book the meeting and close the conversation.",
}

# For each step, in plain Spanish: the ONE thing to do now, and the exact
# condition that makes the step "done". The panel shows both on every step.
TODO = {
    "name": "Escribe el nombre de tu empresa, tu nombre (el que firma los correos) y qué vendes, y pulsa «Guardar y continuar».",
    "connect": "Pega tu clave (token) de Apify y pulsa «Guardar y continuar».",
    "ideal": "Abre Tu empresa, escribe el sector y el cargo de quien decide, y guarda.",
    "find": "Elige el país y la ciudad, mira el costo estimado y pulsa «Buscar 20 negocios (prueba)».",
    "review": "Pulsa «Enriquecer». Sellbird lee los sitios y busca al dueño con las herramientas gratis; no gasta dinero.",
    "qualify": "Abre Empresas: ya salen ordenadas por Encaje, de mayor a menor. Empieza por las primeras.",
    "approve": "Abre la bandeja, lee cada correo y pulsa Aprobar u Omitir.",
    "send": "Conecta el buzón desde el que saldrán los correos.",
    "replies": "Abre Respuestas y contesta usando el borrador que Sellbird propone.",
}
DONE_WHEN = {
    "name": "Termina cuando quedan guardados el nombre de tu empresa y lo que vendes.",
    "connect": "Termina cuando la clave de Apify queda guardada.",
    "ideal": "Termina cuando el sector de tu cliente ideal deja de ser el de ejemplo.",
    "find": "Termina cuando hay al menos una empresa encontrada.",
    "review": "Termina cuando no queda ningún sitio sin leer ni empresa sin buscarle dueño. "
              "Si una herramienta no tiene clave y no avanza, puedes saltar este paso.",
    "qualify": "Termina cuando Sellbird ya tiene al menos una persona a quien escribirle. "
               "Si ya revisaste la lista, puedes saltar este paso.",
    "approve": "Termina cuando no queda ningún correo esperando y al menos uno está aprobado.",
    "send": "Termina cuando sale el primer correo.",
    "replies": "Termina cuando llega la primera respuesta.",
}
# Steps a person may skip on purpose (the others are needed for the rest to work).
SKIPPABLE = {"ideal", "find", "review", "qualify"}

# Shown on step 5 when every site was tried and none could be read.
NO_SITE_READ = ("No se pudo leer ningún sitio web. Revisa que las empresas tengan sitio y que "
                "el servidor tenga internet; después pulsa «Enriquecer» otra vez.")

# The mini-checklist of "Completar los datos": (label, the register's missing-label).
CHECKLIST = [
    ("Sitios leídos", "Website read"),
    ("Dueño encontrado", "Person named"),
    ("Correo verificado de contacto", "Verified email"),
    ("WhatsApp o teléfono", "Phone or WhatsApp"),
]


def journey(stats: dict) -> list[dict]:
    """Steps with ``state`` done / current / todo and a count to show."""
    n = lambda k: int(stats.get(k) or 0)  # noqa: E731
    companies = n("companies")
    done = {
        # The company name and what it sells (an absent count means "not asked").
        "name": bool(stats.get("company_named")) and bool(stats.get("product_set", True)),
        "connect": bool(stats.get("tools_connected")) or companies > 0,
        "ideal": bool(stats.get("ideal_set")),
        "find": companies > 0,
        # Trying is not reading: with the count present, at least one site must
        # really have been read, or the step stays open and says so.
        "review": companies > 0 and n("unprofiled") == 0 and n("people_pending") == 0
                  and ("sites_read" not in stats or n("sites_read") > 0),
        "qualify": n("prospects") > 0,
        "approve": (n("outbox_approved") + n("sent")) > 0 and n("outbox_pending") == 0,
        "send": n("sent") > 0,
        "replies": n("conversations") > 0,
    }
    counts = {
        "find": companies, "review": companies - n("unprofiled") if companies else 0,
        "qualify": n("prospects"), "approve": n("outbox_pending"),
        "send": n("sent"), "replies": n("conversations"),
    }
    skipped = set(stats.get("skipped") or []) & SKIPPABLE
    enrich = stats.get("enrich") or {}
    total = int(enrich.get("total") or 0)
    out, current_set, blocked = [], False, False
    for step_id, label, text, tab, action in STEPS:
        # A step counts as done only when every earlier one is: the path never
        # shows a later step finished before the one you are on.
        is_done = (done[step_id] or step_id in skipped) and not blocked
        if not is_done:
            blocked = True
        state = "done" if is_done else "todo"
        if state == "todo" and not current_set:
            state, current_set = "current", True
        out.append({"id": step_id, "label": label, "text": text, "tab": tab,
                    "action": action, "state": state, "count": counts.get(step_id),
                    "help": HELP[step_id], "why": WHY[step_id], "after": AFTER[step_id],
                    "todo": TODO[step_id], "done_when": DONE_WHEN[step_id],
                    "skippable": step_id in SKIPPABLE, "skipped": step_id in skipped})
        if step_id == "review" and total:
            missing = enrich.get("missing") or {}
            out[-1]["checklist"] = [{"label": lbl, "done": max(0, total - int(missing.get(key) or 0)),
                                     "total": total} for lbl, key in CHECKLIST]
    for s in out:
        if (s["id"] == "review" and s["state"] == "current" and companies > 0
                and "sites_read" in stats and n("sites_read") == 0
                and n("unprofiled") == 0 and n("people_pending") == 0):
            s["text"] = NO_SITE_READ
    # Sending needs an inbox: say so on the send step when none is connected.
    for s in out:
        if s["id"] == "send" and s["state"] != "done" and not stats.get("email_connected"):
            s["text"] = "Connect an inbox first, then approved emails can go out."
    return out
