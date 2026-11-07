"""Send the package through Gmail SMTP using an App Password kept in the OS keyring."""
from __future__ import annotations

import mimetypes
import os
import smtplib
import ssl
from email.message import EmailMessage

from .config import Config
from .report import Package

KEYRING_SERVICE = "vira-bridge"


def get_app_password(address: str) -> str:
    pw = os.environ.get("VIRA_GMAIL_APP_PASSWORD")
    if pw:
        return pw
    try:
        import keyring

        pw = keyring.get_password(KEYRING_SERVICE, address)
    except Exception:
        pw = None
    if not pw:
        raise SystemExit("Gmail App Password not found. Run:  vira secret set")
    return pw.replace(" ", "")


def build_message(cfg: Config, pkg: Package) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = pkg.subject
    msg["From"] = f"Vira Bridge <{cfg.gmail_address}>"
    msg["To"] = cfg.gmail_to
    msg["X-Vira-Bridge"] = pkg.report["schema"]
    msg.set_content(pkg.text)
    msg.add_alternative(pkg.html, subtype="html")
    for att in pkg.attachments:
        ctype, _ = mimetypes.guess_type(att.name)
        maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
        msg.add_attachment(att.read_bytes(), maintype=maintype, subtype=subtype, filename=att.name)
    return msg


def send(cfg: Config, pkg: Package) -> None:
    if not cfg.gmail_address or "YOUR_GMAIL" in cfg.gmail_address:
        raise SystemExit("Set gmail.address in config.yaml")
    msg = build_message(cfg, pkg)
    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ctx, timeout=120) as s:
        s.login(cfg.gmail_address, get_app_password(cfg.gmail_address))
        s.send_message(msg)
