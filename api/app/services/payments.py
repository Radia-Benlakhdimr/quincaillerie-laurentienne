"""Fournisseur de paiement : Stripe (mode test) ou simulé.

- Stripe Checkout : la carte est saisie chez Stripe ; nous ne voyons jamais de
  numéro de carte (portée PCI réduite).
- La commande est confirmée SEULEMENT par le webhook signé (A-ORD-05), jamais par
  la redirection du navigateur (un client pourrait la falsifier).
- Fournisseur simulé : utilisé quand STRIPE_SECRET_KEY est vide (dev local, tests).
  Il produit des événements au même format que Stripe, signés avec le même secret.
"""

import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass

import stripe

from app.core.config import get_settings


@dataclass
class CheckoutSession:
    id: str
    url: str


class PaymentError(Exception):
    pass


def _stripe_ready() -> bool:
    return bool(get_settings().stripe_secret_key)


def create_checkout_session(
    order_id: uuid.UUID, number: str, lines: list[dict], email: str, lang: str
) -> CheckoutSession:
    s = get_settings()
    success = f"{s.public_web_url}/orders/{order_id}?paid=1"
    cancel = f"{s.public_web_url}/cart?cancelled=1"
    if not _stripe_ready():
        sid = f"cs_test_sim_{uuid.uuid4().hex[:24]}"
        return CheckoutSession(id=sid, url=f"{s.public_web_url}/checkout/simulated?session={sid}&order={order_id}")
    try:
        session = stripe.checkout.Session.create(
            api_key=s.stripe_secret_key,
            mode="payment",
            customer_email=email,
            locale="fr-CA" if lang == "fr" else "en",
            client_reference_id=str(order_id),
            metadata={"order_id": str(order_id), "order_number": number},
            payment_intent_data={"metadata": {"order_id": str(order_id)}},
            # Une seule ligne au total TTC calculé par NOTRE serveur : Stripe ne recalcule rien.
            line_items=[
                {
                    "quantity": 1,
                    "price_data": {
                        "currency": s.stripe_currency,
                        "unit_amount": sum(line["amount"] for line in lines),
                        "product_data": {"name": f"Commande {number}"},
                    },
                }
            ],
            expires_at=int(time.time()) + 31 * 60,  # minimum Stripe : 30 min
            success_url=success,
            cancel_url=cancel,
        )
    except stripe.StripeError as exc:  # pragma: no cover - dépend du réseau
        raise PaymentError(str(exc)) from exc
    return CheckoutSession(id=session.id, url=session.url)


def refund(payment_intent_id: str | None, amount_cents: int) -> str:
    s = get_settings()
    if not _stripe_ready() or not payment_intent_id or payment_intent_id.startswith("pi_sim_"):
        return f"re_sim_{uuid.uuid4().hex[:16]}"
    try:  # pragma: no cover - dépend du réseau
        r = stripe.Refund.create(api_key=s.stripe_secret_key, payment_intent=payment_intent_id, amount=amount_cents)
        return r.id
    except stripe.StripeError as exc:  # pragma: no cover
        raise PaymentError(str(exc)) from exc


def verify_webhook(payload: bytes, sig_header: str | None) -> dict:
    """Vérifie la signature Stripe (HMAC-SHA256 + tolérance de 5 min). Lève ValueError sinon."""
    if not sig_header:
        raise ValueError("missing signature")
    secret = get_settings().stripe_webhook_secret
    try:
        event = stripe.Webhook.construct_event(payload, sig_header, secret, tolerance=300)
    except (stripe.SignatureVerificationError, ValueError) as exc:
        raise ValueError("invalid signature") from exc
    return event.to_dict() if hasattr(event, "to_dict") else dict(event)


def sign_payload(payload: bytes, secret: str | None = None, timestamp: int | None = None) -> str:
    """Produit un en-tête Stripe-Signature valide (tests et simulateur de paiement)."""
    secret = secret or get_settings().stripe_webhook_secret
    ts = timestamp or int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def simulated_event(
    session_id: str, order_id: uuid.UUID, amount: int, event_type: str = "checkout.session.completed"
) -> bytes:
    return json.dumps(
        {
            "id": f"evt_sim_{uuid.uuid4().hex[:20]}",
            "object": "event",
            "type": event_type,
            "data": {
                "object": {
                    "id": session_id,
                    "object": "checkout.session",
                    "payment_intent": f"pi_sim_{uuid.uuid4().hex[:16]}",
                    "amount_total": amount,
                    "metadata": {"order_id": str(order_id)},
                    "client_reference_id": str(order_id),
                }
            },
        }
    ).encode()
