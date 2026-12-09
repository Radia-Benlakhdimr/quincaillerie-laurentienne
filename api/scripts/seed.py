"""Données d'amorçage : 3 magasins, arborescence de catégories, ≥ 150 produits,
stocks par magasin, comptes de démonstration pour chaque rôle, promotions,
commandes historiques (pour le tableau de bord).

Usage :  python -m scripts.seed            (refuse si des produits existent déjà)
         python -m scripts.seed --reset    (vide d'abord les tables — DEV SEULEMENT)

Les identifiants sont écrits dans `seed-credentials.local.txt` (ignoré par git) :
ils se transmettent au responsable du projet EN PRIVÉ, jamais dans le README.
Toutes les données sont fictives (règle 13 du cahier des charges).
"""

import argparse
import os
import random
import secrets
import sys
from datetime import timedelta
from pathlib import Path

import pyotp
from sqlalchemy import func, select, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.security import encrypt_secret, hash_password, utcnow  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    Category,
    Consent,
    Inventory,
    Order,
    OrderItem,
    OrderStatusHistory,
    Product,
    ProductImage,
    PromoCode,
    Promotion,
    StaffAssignment,
    StockMovement,
    Store,
    User,
)
from app.services.pricing import compute_totals  # noqa: E402

RNG = random.Random(1978)  # année de fondation : données reproductibles

STORES = [
    ("SJ", "Saint-Jérôme", "455, rue Labelle, Saint-Jérôme (QC) J7Z 5L2", "450 555-0101"),
    ("SA", "Sainte-Agathe-des-Monts", "120, rue Principale Est, Sainte-Agathe-des-Monts (QC) J8C 1K3", "819 555-0102"),
    ("MT", "Mont-Tremblant", "905, rue de Saint-Jovite, Mont-Tremblant (QC) J8E 3J8", "819 555-0103"),
]
HOURS = {
    "mon": ["08:00", "21:00"],
    "tue": ["08:00", "21:00"],
    "wed": ["08:00", "21:00"],
    "thu": ["08:00", "21:00"],
    "fri": ["08:00", "21:00"],
    "sat": ["08:00", "17:00"],
    "sun": ["09:00", "17:00"],
}

# (slug, fr, en, parent)
CATEGORIES = [
    ("outils", "Outils", "Tools", None),
    ("outils-electriques", "Outils électriques", "Power tools", "outils"),
    ("perceuses", "Perceuses", "Drills", "outils-electriques"),
    ("scies", "Scies", "Saws", "outils-electriques"),
    ("outils-a-main", "Outils à main", "Hand tools", "outils"),
    ("marteaux", "Marteaux", "Hammers", "outils-a-main"),
    ("tournevis", "Tournevis", "Screwdrivers", "outils-a-main"),
    ("mesure", "Mesure et traçage", "Measuring & layout", "outils-a-main"),
    ("quincaillerie", "Quincaillerie", "Hardware", None),
    ("vis-clous", "Vis et clous", "Screws & nails", "quincaillerie"),
    ("ancrages", "Ancrages muraux", "Wall anchors", "quincaillerie"),
    ("plomberie", "Plomberie", "Plumbing", None),
    ("robinetterie", "Robinetterie", "Faucets", "plomberie"),
    ("raccords", "Tuyaux et raccords", "Pipes & fittings", "plomberie"),
    ("electricite", "Électricité", "Electrical", None),
    ("eclairage", "Ampoules et éclairage", "Bulbs & lighting", "electricite"),
    ("fils-rallonges", "Fils et rallonges", "Wire & extension cords", "electricite"),
    ("peinture", "Peinture", "Paint", None),
    ("peinture-interieure", "Peinture intérieure", "Interior paint", "peinture"),
    ("pinceaux-rouleaux", "Pinceaux et rouleaux", "Brushes & rollers", "peinture"),
    ("jardinage", "Jardinage", "Garden", None),
    ("terre-engrais", "Terre et engrais", "Soil & fertilizer", "jardinage"),
    ("outils-jardin", "Outils de jardin", "Garden tools", "jardinage"),
    ("saisonnier", "Saisonnier", "Seasonal", None),
    ("neige", "Pelles et souffleuses", "Shovels & snowblowers", "saisonnier"),
    ("deglacants", "Déglaçants", "Ice melt", "saisonnier"),
]


def _products() -> list[dict]:
    """Construit ≥ 150 produits bilingues à partir de gabarits réalistes."""
    out: list[dict] = []

    def add(cat, prefix, fr, en, brand, price, specs, desc_fr, desc_en):
        out.append(
            {
                "cat": cat,
                "sku": f"{prefix}-{len(out) + 1001}",
                "name_fr": fr,
                "name_en": en,
                "brand": brand,
                "price": price,
                "specs": specs,
                "description_fr": desc_fr,
                "description_en": desc_en,
            }
        )

    for brand in ("DeWalt", "Milwaukee", "Makita", "Ryobi"):
        for volts, price in ((12, 11999), (18, 17999), (20, 21999)):
            add(
                "perceuses",
                "PER",
                f"Perceuse-visseuse sans fil {volts} V {brand}",
                f"{brand} {volts}V cordless drill/driver",
                brand,
                price + RNG.choice((0, 1000, 2000)),
                {"tension_v": volts, "mandrin_mm": 13, "batteries": 2, "garantie_ans": 3},
                f"Perceuse-visseuse compacte {volts} V, mandrin 13 mm, 2 batteries et chargeur inclus.",
                f"Compact {volts}V drill/driver, 13 mm chuck, 2 batteries and charger included.",
            )
        add(
            "perceuses",
            "PER",
            f"Perceuse à percussion 20 V {brand}",
            f"{brand} 20V hammer drill",
            brand,
            24999,
            {"tension_v": 20, "percussion": True, "coups_min": 34000},
            "Perceuse à percussion pour béton et brique.",
            "Hammer drill for concrete and brick.",
        )
    for brand in ("DeWalt", "Makita", "Ryobi", "Milwaukee"):
        add(
            "scies",
            "SCI",
            f"Scie circulaire 7 1/4 po {brand}",
            f"{brand} 7-1/4 in circular saw",
            brand,
            15999,
            {"lame_po": 7.25, "amperes": 15},
            "Scie circulaire 15 A avec lame au carbure.",
            "15 A circular saw with carbide blade.",
        )
        add(
            "scies",
            "SCI",
            f"Scie sauteuse {brand}",
            f"{brand} jigsaw",
            brand,
            11999,
            {"vitesse_variable": True},
            "Scie sauteuse à vitesse variable, changement de lame sans outil.",
            "Variable-speed jigsaw, tool-free blade change.",
        )
        add(
            "scies",
            "SCI",
            f"Scie alternative sans fil {brand}",
            f"{brand} cordless reciprocating saw",
            brand,
            18999,
            {"course_mm": 29},
            "Scie alternative pour démolition et élagage.",
            "Reciprocating saw for demolition and pruning.",
        )
    for brand, price in (("Stanley", 2499), ("Estwing", 4499), ("Irwin", 2999)):
        for oz in (16, 20):
            add(
                "marteaux",
                "MAR",
                f"Marteau de charpentier {oz} oz {brand}",
                f"{brand} {oz} oz framing hammer",
                brand,
                price + (oz - 16) * 150,
                {"poids_oz": oz, "manche": "acier"},
                "Marteau à panne fendue, manche antivibration.",
                "Claw hammer with anti-vibration handle.",
            )
    for brand in ("Stanley", "Irwin", "Craftsman", "Milwaukee"):
        add(
            "tournevis",
            "TOU",
            f"Ensemble de tournevis 10 pièces {brand}",
            f"{brand} 10-piece screwdriver set",
            brand,
            2999,
            {"pieces": 10, "embouts": ["Robertson", "Phillips", "plat"]},
            "Tournevis Robertson, Phillips et plats.",
            "Robertson, Phillips and slotted screwdrivers.",
        )
        add(
            "tournevis",
            "TOU",
            f"Tournevis multi-embouts 11-en-1 {brand}",
            f"{brand} 11-in-1 multi-bit screwdriver",
            brand,
            1999,
            {"embouts": 11},
            "Tournevis compact à embouts interchangeables.",
            "Compact screwdriver with interchangeable bits.",
        )
    for brand in ("Stanley", "Empire", "Johnson"):
        add(
            "mesure",
            "MES",
            f"Équerre de charpentier 24 po {brand}",
            f"{brand} 24 in framing square",
            brand,
            1899,
            {"longueur_po": 24, "materiau": "acier"},
            "Équerre en acier gravée, échelles impériales et métriques.",
            "Etched steel framing square, imperial and metric scales.",
        )
        add(
            "mesure",
            "MES",
            f"Ruban à mesurer 25 pi {brand}",
            f"{brand} 25 ft tape measure",
            brand,
            1999,
            {"longueur_pi": 25},
            "Ruban à mesurer à boîtier robuste.",
            "Tape measure with rugged case.",
        )
        add(
            "mesure",
            "MES",
            f"Niveau 48 po {brand}",
            f"{brand} 48 in level",
            brand,
            3999,
            {"longueur_po": 48, "fioles": 3},
            "Niveau en aluminium avec 3 fioles.",
            "Aluminum level with 3 vials.",
        )
    for size, price in (("n° 8 x 1 1/4 po", 899), ("n° 8 x 2 po", 1099), ("n° 10 x 3 po", 1499)):
        for brand in ("Reliable", "Paulin", "GRK"):
            add(
                "vis-clous",
                "VIS",
                f"Vis à bois Robertson {size} (boîte de 100) {brand}",
                f"{brand} Robertson wood screws {size.replace('n°', '#').replace('po', 'in')} (box of 100)",
                brand,
                price + (300 if brand == "GRK" else 0),
                {"tete": "Robertson", "quantite": 100},
                "Vis à bois tête Robertson, filetage profond.",
                "Robertson-head wood screws, deep thread.",
            )
    for brand in ("Paulin", "Reliable"):
        add(
            "vis-clous",
            "CLO",
            f"Clous ordinaires 3 1/2 po (5 lb) {brand}",
            f"{brand} 3-1/2 in common nails (5 lb)",
            brand,
            1599,
            {"poids_lb": 5},
            "Clous galvanisés pour charpente.",
            "Galvanized framing nails.",
        )
    anchors = [
        (
            "Ancrages autoforeurs pour gypse (25)",
            "Self-drilling drywall anchors (25)",
            799,
            {"charge_kg": 23, "support": "gypse"},
        ),
        ("Boulons à ailettes 1/4 po (10)", "1/4 in toggle bolts (10)", 1199, {"charge_kg": 45, "support": "gypse"}),
        ("Ancrages à bascule SnapToggle (4)", "SnapToggle anchors (4)", 1699, {"charge_kg": 108, "support": "gypse"}),
        (
            "Ancrages à béton Tapcon 1/4 x 2 3/4 po (25)",
            "Tapcon 1/4 x 2-3/4 in concrete screws (25)",
            1999,
            {"support": "béton"},
        ),
        (
            "Chevilles de plastique (100)",
            "Plastic plugs (100)",
            599,
            {"charge_kg": 10, "support": "brique, béton léger"},
        ),
        (
            "Ancrages à expansion pour béton 3/8 po (10)",
            "3/8 in concrete wedge anchors (10)",
            1899,
            {"support": "béton"},
        ),
    ]
    for brand in ("Paulin", "Toggler", "Cobra"):
        for fr, en, price, specs in anchors:
            add(
                "ancrages",
                "ANC",
                f"{fr} {brand}",
                f"{brand} {en}",
                brand,
                price,
                specs,
                "Voir le guide d'achat des ancrages muraux pour choisir selon le poids et le support.",
                "See the wall-anchor buying guide to choose by weight and wall type.",
            )
    for brand in ("Moen", "Delta", "Riobel"):
        add(
            "robinetterie",
            "ROB",
            f"Robinet de cuisine à douchette {brand}",
            f"{brand} pull-down kitchen faucet",
            brand,
            18999,
            {"finition": "acier inoxydable"},
            "Robinet monocommande avec douchette rétractable.",
            "Single-handle faucet with pull-down sprayer.",
        )
        add(
            "robinetterie",
            "ROB",
            f"Robinet de salle de bain {brand}",
            f"{brand} bathroom faucet",
            brand,
            11999,
            {"trous": 1},
            "Robinet de lavabo à poignée unique.",
            "Single-handle lavatory faucet.",
        )
        add(
            "robinetterie",
            "ROB",
            f"Cartouche de remplacement {brand}",
            f"{brand} replacement cartridge",
            brand,
            2799,
            {"compatible": brand},
            "Cartouche de remplacement pour robinet qui fuit.",
            "Replacement cartridge for a leaky faucet.",
        )
    for item in (
        ("Raccord PEX 1/2 po (10)", "1/2 in PEX fittings (10)", 1299),
        ("Tuyau PEX 1/2 po x 100 pi", "1/2 in x 100 ft PEX pipe", 5999),
        ("Ruban de téflon (3)", "Teflon tape (3)", 399),
        ("Clé à tuyau 14 po", "14 in pipe wrench", 3499),
        ("Raccord à compression 1/2 po", "1/2 in compression fitting", 699),
        ("Débouchoir à ventouse", "Plunger", 1499),
    ):
        for brand in ("SharkBite", "Watts"):
            add(
                "raccords",
                "PLB",
                f"{item[0]} {brand}",
                f"{brand} {item[1]}",
                brand,
                item[2],
                {},
                "Article de plomberie résidentielle.",
                "Residential plumbing item.",
            )
    for brand in ("Philips", "Feit", "GE"):
        for watts, price in ((9, 999), (11, 1299), (15, 1599)):
            add(
                "eclairage",
                "ECL",
                f"Ampoules DEL {watts} W blanc doux (4) {brand}",
                f"{brand} {watts}W soft white LED bulbs (4)",
                brand,
                price,
                {"puissance_w": watts, "culot": "E26", "kelvin": 2700},
                "Ampoules DEL à intensité réglable.",
                "Dimmable LED bulbs.",
            )
    for brand in ("Southwire", "Woods"):
        for length, price in ((25, 2499), (50, 3999), (100, 6999)):
            add(
                "fils-rallonges",
                "ELE",
                f"Rallonge extérieure {length} pi calibre 14 {brand}",
                f"{brand} {length} ft 14-gauge outdoor extension cord",
                brand,
                price,
                {"longueur_pi": length, "calibre": 14},
                "Rallonge certifiée CSA pour usage extérieur.",
                "CSA-certified outdoor extension cord.",
            )
        add(
            "fils-rallonges",
            "ELE",
            f"Testeur de tension sans contact {brand}",
            f"{brand} non-contact voltage tester",
            brand,
            2499,
            {},
            "Vérifie l'absence de tension avant de travailler.",
            "Checks for voltage before you work.",
        )
    for brand in ("Sico", "Benjamin Moore", "Behr"):
        for fini, finish, price in (
            ("mat", "flat", 5499),
            ("velours", "eggshell", 5799),
            ("perle", "pearl", 5999),
            ("semi-lustré", "semi-gloss", 6199),
        ):
            add(
                "peinture-interieure",
                "PEI",
                f"Peinture intérieure fini {fini} 3,78 L {brand}",
                f"{brand} interior paint {finish} finish 3.78 L",
                brand,
                price,
                {"fini": fini, "volume_l": 3.78},
                "Peinture acrylique lavable, faible COV.",
                "Washable low-VOC acrylic paint.",
            )
    for item in (
        ("Pinceau à angle 2 1/2 po", "2-1/2 in angled brush", 1599),
        ("Rouleau 9 po poils 3/8 po (3)", "9 in roller covers 3/8 in nap (3)", 1299),
        ("Bac à peinture et rouleau", "Paint tray and roller kit", 1999),
        ("Ruban de masquage 36 mm", "36 mm painter's tape", 899),
    ):
        for brand in ("Purdy", "Wooster"):
            add(
                "pinceaux-rouleaux",
                "PIN",
                f"{item[0]} {brand}",
                f"{brand} {item[1]}",
                brand,
                item[2],
                {},
                "Accessoire de peinture.",
                "Painting accessory.",
            )
    for item in (
        ("Terre à jardin 30 L", "Garden soil 30 L", 699),
        ("Terreau pour potager 50 L", "Vegetable garden mix 50 L", 1299),
        ("Compost marin 30 L", "Marine compost 30 L", 899),
        ("Engrais tout usage 20-20-20 (1 kg)", "All-purpose fertilizer 20-20-20 (1 kg)", 1499),
        ("Paillis de cèdre 56 L", "Cedar mulch 56 L", 799),
    ):
        for brand in ("Fafard", "Premier Tech"):
            add(
                "terre-engrais",
                "JAR",
                f"{item[0]} {brand}",
                f"{brand} {item[1]}",
                brand,
                item[2],
                {},
                "Produit de jardinage.",
                "Gardening product.",
            )
    for item in (
        ("Pelle ronde à manche long", "Long-handle round shovel", 2999),
        ("Râteau à feuilles", "Leaf rake", 1999),
        ("Sécateur à lames franches", "Bypass pruner", 2499),
        ("Brouette 6 pi³", "6 cu ft wheelbarrow", 12999),
        ("Tuyau d'arrosage 50 pi", "50 ft garden hose", 3999),
    ):
        for brand in ("Garant", "Fiskars"):
            add(
                "outils-jardin",
                "OJA",
                f"{item[0]} {brand}",
                f"{brand} {item[1]}",
                brand,
                item[2],
                {},
                "Outil de jardin.",
                "Garden tool.",
            )
    for item in (
        ("Pelle à neige ergonomique 24 po", "24 in ergonomic snow shovel", 3999),
        ("Grattoir à toiture 20 pi", "20 ft roof rake", 6999),
        ("Pousse-neige à lame 36 po", "36 in snow pusher", 4999),
    ):
        for brand in ("Garant", "Yardworks"):
            add(
                "neige",
                "NEI",
                f"{item[0]} {brand}",
                f"{brand} {item[1]}",
                brand,
                item[2],
                {},
                "Équipement de déneigement.",
                "Snow removal equipment.",
            )
    for brand, stage, price in (
        ("Toro", "1 phase", 79999),
        ("Ariens", "2 phases", 149999),
        ("Craftsman", "2 phases", 119999),
        ("Toro", "électrique", 49999),
    ):
        add(
            "neige",
            "SOU",
            f"Souffleuse à neige {stage} {brand}",
            f"{brand} {stage.replace('phases', 'stage').replace('phase', 'stage').replace('électrique', 'electric')} snowblower",
            brand,
            price,
            {"type": stage},
            "Souffleuse à neige — voir le guide d'achat pour choisir selon votre entrée.",
            "Snowblower — see the buying guide to choose for your driveway.",
        )
    for item in (
        ("Sel de déglaçage 10 kg", "Ice melt salt 10 kg", 1299),
        ("Déglaçant sans danger pour animaux 9 kg", "Pet-safe ice melt 9 kg", 2499),
        ("Abrasif sable et gravier 20 kg", "Sand and grit traction aid 20 kg", 999),
    ):
        for brand in ("Sifto", "Mr. Ice"):
            add(
                "deglacants",
                "DEG",
                f"{item[0]} {brand}",
                f"{brand} {item[1]}",
                brand,
                item[2],
                {},
                "Produit d'hiver.",
                "Winter product.",
            )
    return out


def seed(reset: bool) -> None:
    db = SessionLocal()
    if db.scalar(select(func.count()).select_from(Product)) and not reset:
        print("Des produits existent déjà. Utilisez --reset (développement seulement).")
        return
    if reset:
        tables = (
            "chat_feedback, chat_messages, chat_sessions, document_chunks, kb_documents, audit_logs, "
            "order_status_history, order_items, stock_movements, orders, payment_events, promo_codes, promotions, "
            "cart_items, carts, adjustment_requests, inventory, product_images, reviews, products, categories, "
            "staff_assignments, consents, refresh_tokens, password_reset_tokens, email_verification_tokens, users, stores"
        )
        db.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        db.commit()

    stores = []
    for code, name, address, phone in STORES:
        s = Store(code=code, name=name, address=address, phone=phone, opening_hours=HOURS)
        db.add(s)
        stores.append(s)
    db.flush()

    cats: dict[str, Category] = {}
    for slug, fr, en, parent in CATEGORIES:
        c = Category(slug=slug, name_fr=fr, name_en=en, parent_id=cats[parent].id if parent else None)
        db.add(c)
        db.flush()
        cats[slug] = c

    products: list[Product] = []
    for p in _products():
        prod = Product(
            sku=p["sku"],
            name_fr=p["name_fr"],
            name_en=p["name_en"],
            brand=p["brand"],
            category_id=cats[p["cat"]].id,
            price_cents=p["price"],
            specs=p["specs"],
            description_fr=p["description_fr"],
            description_en=p["description_en"],
        )
        prod.images.append(
            ProductImage(url=f"/media/placeholders/{p['cat']}.svg", alt_fr=p["name_fr"], alt_en=p["name_en"])
        )
        db.add(prod)
        products.append(prod)
    db.flush()

    password = os.environ.get("SEED_PASSWORD") or "Ql-" + secrets.token_urlsafe(12)
    creds = [f"Mot de passe commun des comptes de démonstration : {password}", ""]
    pw_hash = hash_password(password)
    now = utcnow()

    def user(email, role, first, last, store_codes=(), lang="fr"):
        u = User(
            email=email,
            password_hash=pw_hash,
            role=role,
            first_name=first,
            last_name=last,
            language=lang,
            email_verified_at=now,
        )
        if role != "client":
            secret = pyotp.random_base32()
            u.mfa_secret, u.mfa_enabled = encrypt_secret(secret), True
            creds.append(f"{role:8} {email:40} secret TOTP : {secret}")
        else:
            creds.append(f"{role:8} {email}")
        db.add(u)
        db.flush()
        for code in store_codes:
            db.add(StaffAssignment(user_id=u.id, store_id=next(s.id for s in stores if s.code == code)))
        if role == "client":
            db.add(Consent(user_id=u.id, type="privacy", version="2026-10"))
        return u

    user("admin@quincaillerie-laurentienne.test", "admin", "Hélène", "Gagnon")
    for code, city in (("SJ", "sj"), ("SA", "sa"), ("MT", "mt")):
        user(f"gerant.{city}@quincaillerie-laurentienne.test", "manager", "Gérant", code, [code])
        user(f"commis.{city}@quincaillerie-laurentienne.test", "clerk", "Commis", code, [code])
    clients = [
        user("client1@exemple.test", "client", "Julie", "Tremblay"),
        user("client2@exemple.test", "client", "Marc", "Lavoie"),
        user("client.en@example.test", "client", "Sarah", "Miller", lang="en"),
    ]

    # Stocks : quantités variées, quelques ruptures et stocks faibles pour la démo
    target_on_hand: dict[tuple[int, int], int] = {}
    for prod in products:
        for s in stores:
            r = RNG.random()
            qty = 0 if r < 0.06 else RNG.randint(1, 4) if r < 0.18 else RNG.randint(8, 60)
            target_on_hand[(prod.id, s.id)] = qty
    # Un produit vedette à 5 unités au magasin 1 pour la démonstration du test A-D1
    target_on_hand[(products[0].id, stores[0].id)] = 5

    # Commandes historiques récupérées (30 derniers jours) pour le tableau de bord
    sold: dict[tuple[int, int], int] = {}
    hist_orders = []
    for n in range(60):
        c = RNG.choice(clients)
        s = RNG.choice(stores)
        picks = RNG.sample(products[1:], RNG.randint(1, 4))
        items = [(p, RNG.randint(1, 3)) for p in picks]
        totals = compute_totals(db, items)
        created = now - timedelta(days=RNG.randint(1, 30), hours=RNG.randint(0, 10))
        o = Order(
            number=f"QL-{created:%y}-{n + 1:06d}",
            user_id=c.id,
            store_id=s.id,
            status="picked_up",
            subtotal_cents=totals.subtotal_cents,
            discount_cents=totals.discount_cents,
            gst_cents=totals.gst_cents,
            qst_cents=totals.qst_cents,
            total_cents=totals.total_cents,
            gst_rate_per_100000=totals.gst_rate,
            qst_rate_per_100000=totals.qst_rate,
            customer_last_name=c.last_name,
            created_at=created,
            ready_at=created + timedelta(hours=3),
            picked_up_at=created + timedelta(days=1),
            stripe_payment_intent_id=f"pi_sim_seed{n}",
        )
        db.add(o)
        db.flush()
        for p, q in items:
            db.add(
                OrderItem(
                    order_id=o.id,
                    product_id=p.id,
                    quantity=q,
                    unit_price_cents=p.price_cents,
                    product_name_snapshot=p.name_fr,
                    sku_snapshot=p.sku,
                    prepared=True,
                )
            )
            sold[(p.id, s.id)] = sold.get((p.id, s.id), 0) + q
            hist_orders.append((o, p, s, q, created))
        prev = None
        for i, st in enumerate(("pending_payment", "paid", "preparing", "ready_for_pickup", "picked_up")):
            db.add(
                OrderStatusHistory(
                    order_id=o.id, from_status=prev, to_status=st, created_at=created + timedelta(hours=i)
                )
            )
            prev = st
    db.execute(text("SELECT setval('order_number_seq', 1000)"))

    # Grand livre cohérent : réception initiale = stock final + vendu ; puis réservation/vente
    admin_id = db.scalar(select(User.id).where(User.role == "admin"))
    for (pid, sid), final in target_on_hand.items():
        initial = final + sold.get((pid, sid), 0)
        db.add(Inventory(product_id=pid, store_id=sid, on_hand=final, reserved=0, reorder_threshold=5))
        if initial:
            db.add(
                StockMovement(
                    product_id=pid,
                    store_id=sid,
                    type="reception",
                    quantity=initial,
                    actor_id=admin_id,
                    reason="Inventaire initial (amorçage)",
                    created_at=now - timedelta(days=45),
                )
            )
    for o, p, s, q, created in hist_orders:
        db.add(
            StockMovement(
                product_id=p.id, store_id=s.id, type="reservation", quantity=q, order_id=o.id, created_at=created
            )
        )
        db.add(
            StockMovement(product_id=p.id, store_id=s.id, type="sale", quantity=-q, order_id=o.id, created_at=created)
        )

    # Promotions
    db.add(
        Promotion(
            name="Peinture -15 %",
            type="percent",
            value=1500,
            scope="category",
            category_id=cats["peinture-interieure"].id,
            starts_at=now - timedelta(days=3),
            ends_at=now + timedelta(days=30),
        )
    )
    promo = Promotion(
        name="Code BIENVENUE10",
        type="percent",
        value=1000,
        scope="order",
        starts_at=now - timedelta(days=1),
        ends_at=now + timedelta(days=90),
    )
    db.add(promo)
    db.flush()
    db.add(PromoCode(code="BIENVENUE10", promotion_id=promo.id, max_uses=100))
    db.commit()

    path = Path(__file__).resolve().parents[1] / "seed-credentials.local.txt"
    path.write_text("\n".join(creds) + "\n", encoding="utf-8")
    print(f"OK : {len(stores)} magasins, {len(products)} produits, {len(creds) - 2} comptes.")
    print(f"Identifiants écrits dans {path.name} (NE PAS VERSIONNER — à transmettre en privé).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    seed(ap.parse_args().reset)
