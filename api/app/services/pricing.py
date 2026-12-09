"""Calcul des prix côté serveur (A-ORD-03, RA-A-03, défis A-D2 et A-D6).

Règles :
- Tout est en cents (int). Aucun float n'entre dans un calcul d'argent.
- Les taxes se calculent sur le sous-total APRÈS rabais.
- TPS et TVQ sont calculées séparément puis arrondies au cent, demi vers le haut
  (ROUND_HALF_UP), comme sur un reçu de caisse québécois. Règle documentée dans
  docs/challenges.md (A-D6).
- Les prix envoyés par un client sont ignorés : seules les quantités et les
  identifiants de produits sont lus.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import utcnow
from app.models import Product, PromoCode, Promotion


def round_cents(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def tax_cents(amount_cents: int, rate_per_100000: int) -> int:
    return round_cents(Decimal(amount_cents) * Decimal(rate_per_100000) / Decimal(100000))


@dataclass
class Line:
    product: Product
    quantity: int
    unit_price_cents: int
    discount_cents: int = 0

    @property
    def line_total_cents(self) -> int:
        return self.unit_price_cents * self.quantity


@dataclass
class Totals:
    lines: list[Line]
    subtotal_cents: int
    discount_cents: int
    gst_cents: int
    qst_cents: int
    total_cents: int
    gst_rate: int
    qst_rate: int
    promo_code: PromoCode | None = None
    applied_promotions: list[str] = field(default_factory=list)


def _promo_discount(promo: Promotion, line: Line) -> int:
    if promo.type == "percent":
        return round_cents(Decimal(line.line_total_cents) * Decimal(promo.value) / Decimal(10000))
    return min(promo.value * line.quantity, line.line_total_cents)


def _applies(promo: Promotion, product: Product) -> bool:
    if promo.scope == "product":
        return promo.product_id == product.id
    if promo.scope == "category":
        return promo.category_id == product.category_id
    return False


def active_promotions(db: Session, now: datetime | None = None) -> list[Promotion]:
    now = now or utcnow()
    return list(
        db.scalars(
            select(Promotion).where(
                Promotion.is_active.is_(True),
                Promotion.starts_at <= now,
                Promotion.ends_at >= now,
                Promotion.scope != "order",
                ~Promotion.id.in_(select(PromoCode.promotion_id)),  # promos à code : seulement avec code
            )
        )
    )


def compute_totals(
    db: Session,
    items: list[tuple[Product, int]],
    promo_code: PromoCode | None = None,
) -> Totals:
    s = get_settings()
    promos = active_promotions(db)
    code_promo: Promotion | None = db.get(Promotion, promo_code.promotion_id) if promo_code else None
    lines: list[Line] = []
    applied: set[str] = set()
    for product, qty in items:
        line = Line(product=product, quantity=qty, unit_price_cents=product.price_cents)
        # Meilleur rabais automatique applicable (pas de cumul, règle simple et explicable)
        best, best_name = 0, None
        for p in promos:
            if _applies(p, product):
                d = _promo_discount(p, line)
                if d > best:
                    best, best_name = d, p.name
        if code_promo and code_promo.scope != "order" and _applies(code_promo, product):
            d = _promo_discount(code_promo, line)
            if d > best:
                best, best_name = d, code_promo.name
        if best_name:
            applied.add(best_name)
        line.discount_cents = min(best, line.line_total_cents)
        lines.append(line)

    subtotal = sum(line.line_total_cents for line in lines)
    discount = sum(line.discount_cents for line in lines)
    if code_promo and code_promo.scope == "order":
        base = subtotal - discount
        extra = (
            round_cents(Decimal(base) * Decimal(code_promo.value) / Decimal(10000))
            if code_promo.type == "percent"
            else min(code_promo.value, base)
        )
        discount += extra
        applied.add(code_promo.name)
    taxable = subtotal - discount
    gst = tax_cents(taxable, s.gst_rate_per_100000)
    qst = tax_cents(taxable, s.qst_rate_per_100000)
    return Totals(
        lines=lines,
        subtotal_cents=subtotal,
        discount_cents=discount,
        gst_cents=gst,
        qst_cents=qst,
        total_cents=taxable + gst + qst,
        gst_rate=s.gst_rate_per_100000,
        qst_rate=s.qst_rate_per_100000,
        promo_code=promo_code,
        applied_promotions=sorted(applied),
    )


def format_money(cents: int, lang: str = "fr") -> str:
    dollars = Decimal(cents) / 100
    if lang == "en":
        return f"${dollars:,.2f}"
    return f"{dollars:,.2f} $".replace(",", " ").replace(".", ",")
