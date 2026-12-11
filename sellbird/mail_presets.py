"""Server settings for the mailboxes most people use, so connecting one is a
choice and a password, not four fields to look up."""

PRESETS = [
    {"id": "gmail", "name": "Gmail / Google Workspace",
     "smtp_host": "smtp.gmail.com", "smtp_port": 587, "imap_host": "imap.gmail.com", "imap_port": 993,
     "help": "Turn on 2-step verification, then create an app password at "
             "myaccount.google.com/apppasswords and paste it as the password."},
    {"id": "zoho", "name": "Zoho Mail",
     "smtp_host": "smtp.zoho.com", "smtp_port": 587, "imap_host": "imap.zoho.com", "imap_port": 993,
     "help": "In Zoho Mail: Security, App passwords, then paste it as the password. "
             "Use smtp.zoho.eu / imap.zoho.eu if your account is in Europe."},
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
