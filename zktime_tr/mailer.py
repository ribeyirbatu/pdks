# -*- coding: utf-8 -*-
"""SMTP ile e-posta gönderimi (Gmail, Hotmail/Outlook, Yandex ön ayarlarıyla)."""
import base64
import mimetypes
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

PRESETS = {
    "Gmail": ("smtp.gmail.com", 465, "ssl"),
    "Hotmail / Outlook.com": ("smtp-mail.outlook.com", 587, "starttls"),
    "Office 365": ("smtp.office365.com", 587, "starttls"),
    "Yandex": ("smtp.yandex.com.tr", 465, "ssl"),
    "Özel": ("", 587, "starttls"),
}


class MailError(Exception):
    pass


def enc_pass(p):
    return base64.b64encode(p.encode("utf-8")).decode("ascii") if p else ""


def dec_pass(p):
    try:
        return base64.b64decode(p.encode("ascii")).decode("utf-8") if p else ""
    except Exception:
        return ""


def parse_recipients(text):
    parts = str(text or "").replace(";", ",").replace("\n", ",").split(",")
    return [p.strip() for p in parts if "@" in p]


def send_mail(db, recipients, subject, html, attachments=()):
    rcpt = parse_recipients(",".join(recipients)) if not isinstance(recipients, str) else parse_recipients(recipients)
    if not rcpt:
        raise MailError("Alıcı e-posta adresi yok.")
    host = db.get("smtp_host")
    port = int(db.get("smtp_port") or 587)
    mode = db.get("smtp_guvenlik", "starttls")
    user = db.get("smtp_user")
    pwd = dec_pass(db.get("smtp_pass"))
    if not host or not user:
        raise MailError("E-posta (SMTP) ayarları eksik.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((db.get("gonderen_adi") or "ZKTime Puantaj", user))
    msg["To"] = ", ".join(rcpt)
    msg.set_content("Bu e-posta HTML formatındadır. Raporu görmek için HTML destekli bir istemci kullanın.")
    msg.add_alternative(html, subtype="html")
    for path in attachments:
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        main, sub = ctype.split("/", 1)
        with open(path, "rb") as f:
            msg.add_attachment(f.read(), maintype=main, subtype=sub, filename=os.path.basename(path))

    try:
        ctx = ssl.create_default_context()
        if mode == "ssl":
            s = smtplib.SMTP_SSL(host, port, timeout=30, context=ctx)
        else:
            s = smtplib.SMTP(host, port, timeout=30)
            s.ehlo()
            if mode == "starttls":
                s.starttls(context=ctx)
                s.ehlo()
        with s:
            if pwd:
                s.login(user, pwd)
            s.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise MailError("Kimlik doğrulama hatası. Gmail/Yandex için normal şifre yerine "
                        "'uygulama şifresi' kullanmanız gerekir.")
    except Exception as e:  # noqa
        raise MailError(f"E-posta gönderilemedi: {e}")
    return rcpt
