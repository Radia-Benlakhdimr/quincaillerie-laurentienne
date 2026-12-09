"""Jeton de cueillette signé (A-PCK-01 à 03, RA-A-06).

Format : QL1.<payload base64url>.<signature HMAC-SHA256>
payload = {"o": id commande, "s": id magasin, "n": nonce, "e": expiration (epoch)}

- Infalsifiable : sans `PICKUP_SECRET`, impossible de produire une signature valide.
- Lié à UN magasin : le serveur compare `s` au magasin de la commande ET aux
  affectations du commis.
- Usage unique : on stocke l'empreinte du jeton ; elle passe à NULL à la cueillette,
  donc une deuxième lecture échoue même avec une signature valide.
- Le QR fonctionne hors ligne sur le téléphone : c'est juste ce texte.
"""

import json
import secrets
import uuid
from datetime import timedelta

from app.core.config import get_settings
from app.core.security import b64url, b64url_decode, constant_time_equals, hmac_sign, sha256, utcnow
from app.models import Order

PREFIX = "QL1"


def issue(order: Order) -> str:
    s = get_settings()
    order.pickup_nonce = secrets.token_hex(16)
    order.pickup_expires_at = utcnow() + timedelta(days=s.pickup_token_days)
    token = build(order)
    order.pickup_token_hash = sha256(token)
    return token


def build(order: Order) -> str:
    """Reconstruit le jeton (même nonce, même expiration) pour l'afficher au propriétaire."""
    payload = {
        "o": str(order.id),
        "s": order.store_id,
        "n": order.pickup_nonce,
        "e": int(order.pickup_expires_at.timestamp()),
    }
    body = b64url(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac_sign(f"{PREFIX}.{body}".encode(), get_settings().pickup_secret)
    return f"{PREFIX}.{body}.{sig}"


class PickupTokenError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def parse(token: str) -> dict:
    """Vérifie la signature et l'expiration ; renvoie le contenu. Lève PickupTokenError."""
    try:
        prefix, body, sig = token.strip().split(".")
    except ValueError as exc:
        raise PickupTokenError("pickup_token_malformed") from exc
    if prefix != PREFIX:
        raise PickupTokenError("pickup_token_malformed")
    expected = hmac_sign(f"{PREFIX}.{body}".encode(), get_settings().pickup_secret)
    if not constant_time_equals(sig, expected):
        raise PickupTokenError("pickup_token_forged")
    try:
        data = json.loads(b64url_decode(body))
        uuid.UUID(data["o"])
    except (ValueError, KeyError, TypeError) as exc:
        raise PickupTokenError("pickup_token_malformed") from exc
    if data["e"] < int(utcnow().timestamp()):
        raise PickupTokenError("pickup_token_expired")
    return data
