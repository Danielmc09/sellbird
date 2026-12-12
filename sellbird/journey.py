"""The seven steps of working a market, in order, and which one you are on.

Read only: every step's state comes from numbers Sellbird already keeps. The
current step is the first one not done, so there is never more than one.
"""

from __future__ import annotations

# (id, label, what it is, where it opens, what the button says)
# HELP holds, per step, the plain answer to "what is this and what do I do?".
STEPS = [
    ("connect", "Connect your tools",
     "Add your Apify and Nimbleway keys so Sellbird can find and read businesses.",
     "settings", "Open Sending and keys"),
    ("find", "Find companies",
     "Pick the market and run a search. It shows the cost first.",
     "discover", "Find businesses"),
    ("review", "Review the data",
     "Sellbird reads each website for phones, WhatsApp, emails and Instagram.",
     "companies", "Open Companies"),
    ("qualify", "Qualify",
     "Confirm the signals that make a good prospect, so each company gets a fit score.",
     "signals", "Review signals"),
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
    "connect": "Apify is the service that finds businesses on Google Maps. Create a free account, open "
               "Settings, Integrations, copy your API token and paste it here. Nimbleway is optional.",
    "find": "Pick a country and Sellbird searches its cities. The first run is a small test of 20 places "
            "so you can see the data before spending more.",
    "review": "Look at the list: name, phone, WhatsApp, email and Instagram. If it looks right, go on.",
    "qualify": "Signals are facts about each business (has WhatsApp, has a website). Turn on the free ones "
               "and every company gets a fit score from 0 to 100.",
    "approve": "Sellbird writes one email per person. Nothing goes out until you approve it.",
    "send": "Connect the mailbox the emails go out from. Sellbird respects daily limits and opt-outs.",
    "replies": "When someone answers, it shows up here with a suggested reply for you to approve.",
}


def journey(stats: dict) -> list[dict]:
    """Steps with ``state`` done / current / todo and a count to show."""
    n = lambda k: int(stats.get(k) or 0)  # noqa: E731
    companies = n("companies")
    done = {
        "connect": bool(stats.get("tools_connected")) or companies > 0,
        "find": companies > 0,
        "review": companies > 0 and n("unprofiled") == 0,
        "qualify": n("signals_confirmed") > 0 and n("prospects") > 0,
        "approve": (n("outbox_approved") + n("sent")) > 0 and n("outbox_pending") == 0,
        "send": n("sent") > 0,
        "replies": n("conversations") > 0,
    }
    counts = {
        "find": companies, "review": companies - n("unprofiled") if companies else 0,
        "qualify": n("prospects"), "approve": n("outbox_pending"),
        "send": n("sent"), "replies": n("conversations"),
    }
    out, current_set = [], False
    for step_id, label, text, tab, action in STEPS:
        state = "done" if done[step_id] else "todo"
        if state == "todo" and not current_set:
            state, current_set = "current", True
        out.append({"id": step_id, "label": label, "text": text, "tab": tab,
                    "action": action, "state": state, "count": counts.get(step_id),
                    "help": HELP[step_id]})
    # Sending needs an inbox: say so on the send step when none is connected.
    for s in out:
        if s["id"] == "send" and s["state"] != "done" and not stats.get("email_connected"):
            s["text"] = "Connect an inbox first, then approved emails can go out."
    return out
