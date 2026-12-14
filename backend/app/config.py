"""Settings from the environment. The service refuses to start without the ones it can't run safely without."""
import os
from dataclasses import dataclass, field


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} must be set")
    return value


SSL_MODES = ("disable", "require", "verify-full")


@dataclass(frozen=True)
class DatabaseSsl:
    """TLS to PostgreSQL: disable (local development), require (encrypted, server not verified) or verify-full
    (encrypted, server certificate checked against root_cert and its host name)."""
    mode: str = "require"
    root_cert: str | None = None


@dataclass(frozen=True)
class Settings:
    database_url: str
    admin_token: str
    database_ssl: DatabaseSsl = DatabaseSsl()
    allowed_origins: list[str] = field(default_factory=list)
    # How plans are paid for: "none" (keys managed by the admin) or "stripe".
    billing_provider: str = "none"
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    # Stripe price ID per plan, from STRIPE_PRICE_<PLAN> (e.g. STRIPE_PRICE_PRO_MONTHLY); stored on the plans rows.
    stripe_prices: dict[str, str] = field(default_factory=dict)

    @staticmethod
    def from_env() -> "Settings":
        admin = _required("ADMIN_TOKEN")
        if len(admin) < 32:
            raise RuntimeError("ADMIN_TOKEN must be at least 32 characters: make one with "
                               "python -c 'import secrets; print(secrets.token_urlsafe(32))'")
        url = _required("DATABASE_URL")
        if url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://"):]
        mode = (os.getenv("DATABASE_SSLMODE") or "require").strip().lower()
        if mode not in SSL_MODES:
            raise RuntimeError(f"DATABASE_SSLMODE is one of {', '.join(SSL_MODES)}")
        root = os.getenv("DATABASE_SSLROOTCERT") or None
        if mode == "verify-full" and not root:
            raise RuntimeError("DATABASE_SSLMODE=verify-full needs DATABASE_SSLROOTCERT (the CA certificate file)")
        origins = [o.strip().rstrip("/") for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
        if "*" in origins:
            raise RuntimeError("ALLOWED_ORIGINS lists the sites allowed to call the API from a browser; '*' isn't allowed")
        prices = {k[len("STRIPE_PRICE_"):].lower(): v for k, v in os.environ.items() if k.startswith("STRIPE_PRICE_") and v}
        provider = (os.getenv("BILLING_PROVIDER") or "none").strip().lower()
        if provider not in ("none", "stripe"):
            raise RuntimeError("BILLING_PROVIDER is none or stripe")
        if provider == "stripe":
            _required("STRIPE_SECRET_KEY")
            _required("STRIPE_WEBHOOK_SECRET")
        return Settings(
            database_url=url,
            database_ssl=DatabaseSsl(mode, root),
            admin_token=admin,
            allowed_origins=origins,
            billing_provider=provider,
            stripe_secret_key=os.getenv("STRIPE_SECRET_KEY") or None,
            stripe_webhook_secret=os.getenv("STRIPE_WEBHOOK_SECRET") or None,
            stripe_prices=prices,
        )
