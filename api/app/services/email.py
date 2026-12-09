"""Envoi de courriels (A-AUTH-01/04, A-ORD-08).

Sans SMTP configuré (dev, tests), les courriels sont gardés en mémoire dans
`OUTBOX` et seul leur type est journalisé — jamais l'adresse ni le contenu (ENF-13).
"""

import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

from app.core.config import get_settings

log = logging.getLogger("ql.email")


@dataclass
class SentEmail:
    to: str
    subject: str
    body: str
    kind: str


OUTBOX: list[SentEmail] = []

TEMPLATES = {
    "verify": {
        "fr": ("Confirmez votre courriel", "Bonjour,\n\nConfirmez votre adresse : {link}\n\nCe lien expire dans 24 h."),
        "en": ("Confirm your email", "Hello,\n\nConfirm your address: {link}\n\nThis link expires in 24 h."),
    },
    "reset": {
        "fr": (
            "Réinitialisation du mot de passe",
            "Bonjour,\n\nPour choisir un nouveau mot de passe : {link}\n\nCe lien expire dans 30 minutes et ne fonctionne qu'une fois. Si vous n'avez rien demandé, ignorez ce message.",
        ),
        "en": (
            "Password reset",
            "Hello,\n\nTo choose a new password: {link}\n\nThis link expires in 30 minutes and works once. If you did not ask for this, ignore this message.",
        ),
    },
    "order_confirmed": {
        "fr": (
            "Commande {number} confirmée",
            "Merci! Votre commande {number} est payée.\n\n{summary}\n\nTotal : {total}\nMagasin de cueillette : {store}\n\nNous vous écrirons quand elle sera prête.",
        ),
        "en": (
            "Order {number} confirmed",
            "Thank you! Your order {number} is paid.\n\n{summary}\n\nTotal: {total}\nPickup store: {store}\n\nWe will email you when it is ready.",
        ),
    },
    "order_ready": {
        "fr": (
            "Commande {number} prête pour la cueillette",
            "Votre commande {number} est prête au magasin {store}.\nPrésentez le code QR de votre compte ou de l'application mobile.",
        ),
        "en": (
            "Order {number} ready for pickup",
            "Your order {number} is ready at the {store} store.\nShow the QR code from your account or the mobile app.",
        ),
    },
    "order_refunded": {
        "fr": (
            "Commande {number} remboursée",
            "Votre commande {number} a été annulée et remboursée sur votre mode de paiement d'origine.",
        ),
        "en": (
            "Order {number} refunded",
            "Your order {number} was cancelled and refunded to your original payment method.",
        ),
    },
}


def send_email(to: str, kind: str, lang: str = "fr", **params: str) -> None:
    lang = lang if lang in ("fr", "en") else "fr"
    subject_t, body_t = TEMPLATES[kind][lang]
    subject, body = subject_t.format(**params), body_t.format(**params)
    s = get_settings()
    if not s.smtp_host:
        OUTBOX.append(SentEmail(to, subject, body, kind))
        log.info("email queued (dev outbox)", extra={"event": f"email.{kind}"})
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.email_from, to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
        log.info("email sent", extra={"event": f"email.{kind}"})
    except Exception:  # noqa: BLE001 — un courriel raté ne doit pas annuler une commande
        log.exception("email failed", extra={"event": f"email.{kind}"})
