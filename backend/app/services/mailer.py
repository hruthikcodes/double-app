"""Email over SMTP, through any provider (Oracle Email Delivery, Zoho, Google Workspace…).

Off until SMTP_HOST and SMTP_FROM are set in backend/.env. The connection is always encrypted.
"""

import html
import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from app.core.config import get_settings
from app.core.errors import DeliveryError

log = logging.getLogger("double.mail")

TIMEOUT_SECONDS = 15
IMPLICIT_TLS_PORT = 465


@dataclass(frozen=True)
class Item:
    title: str
    body: str = ""
    url: str | None = None


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    heading: str
    intro: str = ""
    items: tuple[Item, ...] = ()
    button: tuple[str, str] | None = None  # label, URL
    footer: str = ""
    footer_link: tuple[str, str] | None = None
    unsubscribe_url: str | None = None  # mail apps offer an "Unsubscribe" button that posts here


def enabled() -> bool:
    s = get_settings()
    return bool(s.smtp_host and s.smtp_from)


def send(email: Email) -> None:
    """Raises DeliveryError; `everyone` is false when only this address or message is refused."""
    s = get_settings()
    message = build(email)
    tls = ssl.create_default_context()
    try:
        if s.smtp_port == IMPLICIT_TLS_PORT:
            smtp = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=TIMEOUT_SECONDS, context=tls)
        else:
            smtp = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=TIMEOUT_SECONDS)
        with smtp:
            if s.smtp_port != IMPLICIT_TLS_PORT:
                smtp.starttls(context=tls)  # fails when the server can't encrypt
            if s.smtp_username:
                smtp.login(s.smtp_username, s.smtp_password)
            smtp.send_message(message)
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPDataError) as exc:
        raise DeliveryError(f"{type(exc).__name__}: {exc}", everyone=False) from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise DeliveryError(f"{type(exc).__name__}: {exc}", everyone=True) from exc


def send_quietly(email: Email) -> None:
    """For background tasks: a failure is logged, without the message (it may hold a link)."""
    try:
        send(email)
    except DeliveryError as exc:
        log.error("Email “%s” to %s failed: %s", email.subject, email.to, exc)


def build(email: Email) -> EmailMessage:
    s = get_settings()
    message = EmailMessage()
    message["From"] = s.smtp_from
    message["To"] = email.to
    message["Subject"] = " ".join(email.subject.split())
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain=parseaddr(s.smtp_from)[1].rpartition("@")[2])
    message["Auto-Submitted"] = "auto-generated"
    if email.unsubscribe_url:
        message["List-Unsubscribe"] = f"<{email.unsubscribe_url}>"
        message["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    message.set_content(_text(email))
    message.add_alternative(_html(email), subtype="html")
    return message


def _text(email: Email) -> str:
    blocks = [email.heading, email.intro]
    blocks += ["\n".join(filter(None, (f"• {i.title}", i.body, i.url))) for i in email.items]
    if email.button:
        blocks.append(f"{email.button[0]}: {email.button[1]}")
    footer = [email.footer]
    if email.footer_link:
        footer.append(f"{email.footer_link[0]}: {email.footer_link[1]}")
    blocks.append("\n".join(filter(None, ("--", *footer))))
    return "\n\n".join(filter(None, blocks)) + "\n"


FONT = "font-family:'Plus Jakarta Sans',-apple-system,'Segoe UI',Roboto,Arial,sans-serif"
INK, MUTED, FOREST, LIME = "#0F3D2E", "#52675E", "#1F5A41", "#C5F05A"


def _html(email: Email) -> str:
    """One narrow column with inline styles: what every mail app can show."""
    e = html.escape
    body = f'<h1 style="margin:0 0 12px;font-size:22px;line-height:1.3">{e(email.heading)}</h1>'
    if email.intro:
        body += f'<p style="margin:0 0 16px;line-height:1.5">{e(email.intro)}</p>'
    for item in email.items:
        title = e(item.title)
        if item.url:
            title = f'<a href="{e(item.url)}" style="color:{FOREST}">{title}</a>'
        detail = f'<br><span style="color:{MUTED}">{e(item.body)}</span>' if item.body else ""
        body += (
            '<p style="margin:0;padding:12px 0;border-top:1px solid #E5E1D6;line-height:1.5">'
            f"<strong>{title}</strong>{detail}</p>"
        )
    if email.button:
        label, url = email.button
        body += (
            f'<p style="margin:20px 0 0"><a href="{e(url)}" style="display:inline-block;'
            f"padding:12px 22px;border-radius:999px;background:{INK};color:#ffffff;"
            f'font-weight:700;text-decoration:none">{e(label)}</a></p>'
        )
    footer = e(email.footer)
    if email.footer_link:
        label, url = email.footer_link
        footer += f' <a href="{e(url)}" style="color:{MUTED}">{e(label)}</a>'
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width"></head>'
        f'<body style="margin:0;padding:24px 12px;background:#FAF8F3;color:{INK};{FONT}">'
        '<div style="max-width:520px;margin:0 auto">'
        '<p style="margin:0 0 16px;font-size:18px;font-weight:800">'
        f'<span style="padding:2px 8px;border-radius:8px;background:{LIME}">N</span> NextBanyan</p>'
        f'<div style="padding:24px;border-radius:20px;background:#ffffff">{body}</div>'
        f'<p style="margin:16px 4px 0;font-size:12px;line-height:1.5;color:{MUTED}">'
        f"{footer}</p></div></body></html>"
    )
