"""Envío opcional de correo. Solo actúa si el parámetro correo_activo = 1 y
existen las variables de entorno SMTP_HOST (y opcionalmente SMTP_PORT, SMTP_USER,
SMTP_PASSWORD, SMTP_FROM)."""
import logging
import os
import smtplib
from email.message import EmailMessage

from . import parametros

_log = logging.getLogger(__name__)


def enviar_si_activo(db, destinatario, asunto, cuerpo):
    if parametros.obtener(db, "correo_activo", "0") != "1":
        return False
    host = os.environ.get("SMTP_HOST")
    if not host:
        _log.warning("correo_activo=1 pero no hay SMTP_HOST configurado")
        return False
    try:
        msg = EmailMessage()
        msg["From"] = os.environ.get("SMTP_FROM", "solicitudes@universidad.edu")
        msg["To"] = destinatario
        msg["Subject"] = asunto
        msg.set_content(cuerpo)
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=10) as smtp:
            smtp.starttls()
            if os.environ.get("SMTP_USER"):
                smtp.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
            smtp.send_message(msg)
        return True
    except Exception:
        _log.exception("No se pudo enviar el correo a %s", destinatario)
        return False
