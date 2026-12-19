"""Server settings for the mailboxes most people use, so connecting one is a
choice and a password, not four fields to look up."""

PRESETS = [
    {"id": "gmail", "name": "Gmail / Google Workspace",
     "smtp_host": "smtp.gmail.com", "smtp_port": 587, "imap_host": "imap.gmail.com", "imap_port": 993,
     "help": "Turn on 2-step verification, then create an app password at "
             "myaccount.google.com/apppasswords and paste it as the password."},
    {"id": "zoho_pro", "name": "Zoho Mail (your own domain, paid)",
     "smtp_host": "smtppro.zoho.com", "smtp_port": 587, "imap_host": "imappro.zoho.com", "imap_port": 993,
     "help": "For you@yourdomain.com on a paid Zoho plan. Turn on IMAP access (Settings, Mail Accounts), then "
             "Security, App passwords, and paste it as the password. Send from this exact address or one of its aliases."},
    {"id": "zoho", "name": "Zoho Mail (personal or free)",
     "smtp_host": "smtp.zoho.com", "smtp_port": 587, "imap_host": "imap.zoho.com", "imap_port": 993,
     "help": "For @zoho.com or @zohomail.com addresses. In Zoho Mail turn on IMAP access (Settings, Mail Accounts), "
             "then Security, App passwords, and paste it as the password."},
    {"id": "zoho_eu", "name": "Zoho Mail (own domain, Europe)",
     "smtp_host": "smtppro.zoho.eu", "smtp_port": 587, "imap_host": "imappro.zoho.eu", "imap_port": 993,
     "help": "For a paid Zoho account in the European data center (you sign in at mail.zoho.eu). Same steps: IMAP "
             "access on, then an app password."},
    {"id": "zoho_in", "name": "Zoho Mail (own domain, India)",
     "smtp_host": "smtppro.zoho.in", "smtp_port": 587, "imap_host": "imappro.zoho.in", "imap_port": 993,
     "help": "For a paid Zoho account in the India data center (you sign in at mail.zoho.in). Other regions: copy "
             "the server names from Zoho Mail, Settings, Mail Accounts."},
    {"id": "fastmail", "name": "Fastmail",
     "smtp_host": "smtp.fastmail.com", "smtp_port": 587, "imap_host": "imap.fastmail.com", "imap_port": 993,
     "help": "In Fastmail: Settings, Privacy and Security, App passwords (mail access), then paste it."},
    {"id": "yahoo", "name": "Yahoo Mail",
     "smtp_host": "smtp.mail.yahoo.com", "smtp_port": 587, "imap_host": "imap.mail.yahoo.com", "imap_port": 993,
     "help": "In Yahoo account security, generate an app password and paste it."},
    {"id": "other", "name": "Another mailbox", "smtp_host": "", "smtp_port": 587,
     "imap_host": "", "imap_port": 993,
     "help": "Ask your mail provider for the SMTP and IMAP server names, or use their app password."},
]
