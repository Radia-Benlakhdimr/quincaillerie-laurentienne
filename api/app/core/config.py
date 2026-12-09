"""Configuration de l'application.

Toutes les valeurs viennent des variables d'environnement (ENF-02 : aucun secret
dans le dépôt). Voir `.env.example` pour la liste complète.
"""

from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Général ---
    app_name: str = "Quincaillerie Laurentienne API"
    environment: str = "development"  # development | test | production
    debug: bool = False
    api_prefix: str = "/api/v1"
    public_web_url: str = "http://localhost:5173"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173", "http://localhost:8081"])

    # --- Base de données ---
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/quincaillerie"

    # --- Sécurité / jetons ---
    jwt_secret: str = "change-me-dev-only-secret-at-least-32-chars!!"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15  # A-AUTH-02 : ≤ 15 min
    refresh_token_days: int = 7
    email_verify_hours: int = 24
    password_reset_minutes: int = 30  # A-AUTH-04
    # Clé Fernet (32 octets base64) pour chiffrer les secrets MFA. Hors de la BD.
    fernet_key: str = "0g8hQq1t3V4mWbX2yZc5dEf6GhIjKlMnOpQrStUvWx0="
    # Secret HMAC des jetons de cueillette (A-PCK-01).
    pickup_secret: str = "change-me-pickup-secret-dev-only-32chars!!"
    pickup_token_days: int = 14
    cookie_secure: bool = True
    cookie_samesite: str = "strict"

    # --- Verrouillage / débit (A-AUTH-07, ENF-05) ---
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    rate_limit_enabled: bool = True
    rate_limit_login: str = "10/minute"
    rate_limit_register: str = "5/minute"
    rate_limit_password: str = "5/minute"
    rate_limit_chat: str = "20/minute"

    # --- Commerce ---
    reservation_minutes: int = 15  # RA-A-02
    max_qty_per_product: int = 20  # RA-A-07
    gst_rate_per_100000: int = 5000  # 5 %
    qst_rate_per_100000: int = 9975  # 9,975 %
    adjustment_threshold_units: int = 20  # A-INV-03
    adjustment_threshold_cents: int = 50000  # 500 $
    unpicked_days: int = 7  # A-PCK-04
    return_days: int = 30  # RA-A-08

    # --- Stripe (mode test seulement) ---
    stripe_secret_key: str = ""  # sk_test_... ; vide = fournisseur simulé (dev/tests)
    stripe_webhook_secret: str = "whsec_dev_only"
    stripe_currency: str = "cad"

    # --- Courriel ---
    smtp_host: str = ""  # vide = courriels écrits dans les journaux (sans contenu personnel)
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = "Quincaillerie Laurentienne <no-reply@quincaillerie-laurentienne.test>"

    # --- RAG / LLM ---
    openai_api_key: str = ""  # vide = générateur extractif local (dev/tests)
    openai_base_url: str | None = None  # Azure OpenAI ou compatible
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536
    chat_model: str = "gpt-4o-mini"
    rag_top_k: int = 5
    rag_min_score: float = 0.25
    chat_retention_days: int = 90

    # --- Fichiers ---
    media_dir: str = "media"
    max_image_bytes: int = 2 * 1024 * 1024

    # --- Tâches de fond ---
    background_jobs_enabled: bool = True
    job_interval_seconds: int = 60

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def _refuse_dev_secrets_in_production(self) -> "Settings":
        """A05 : l'API ne démarre pas en production avec les valeurs de développement."""
        if not self.is_production:
            return self
        defaults = Settings.model_fields
        problems = [
            name
            for name in ("jwt_secret", "pickup_secret", "fernet_key", "stripe_webhook_secret")
            if getattr(self, name) == defaults[name].default
        ]
        problems += [n for n in ("jwt_secret", "pickup_secret") if len(getattr(self, n)) < 32]
        if not self.stripe_secret_key:
            problems.append("stripe_secret_key")
        if not self.cookie_secure:
            problems.append("cookie_secure")
        if problems:
            raise ValueError("Configuration de production invalide : " + ", ".join(sorted(set(problems))))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
