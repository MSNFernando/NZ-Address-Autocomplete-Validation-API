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
    # How plans are paid for: "none" (keys managed by the admin) or "limestation".
    billing_provider: str = "none"
    limestation_url: str = "https://sandbox-api.limestation.unicrongroup.com"
    limestation_secret_key: str | None = None
    limestation_webhook_secret: str | None = None
    limestation_brand: str | None = None
    # Where customers come back to after paying (the website).
    site_url: str = "https://addresses.example.nz"
    # Plan prices in cents (NZD), from PLAN_PRICES ("starter_monthly=2900,pro_monthly=9900"): only priced plans are sold.
    plan_prices: dict[str, int] = field(default_factory=dict)
    # A failed renewal keeps the plan this long, retried after these many days from each failure (as NewTab does).
    billing_grace_days: int = 30
    billing_retry_days: list[int] = field(default_factory=lambda: [1, 3, 7, 14])
    # How often (seconds) renewals are looked for; 0 turns the job off (tests run it by hand).
    renewal_interval: int = 300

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
        provider = (os.getenv("BILLING_PROVIDER") or "none").strip().lower()
        if provider not in ("none", "limestation"):
            raise RuntimeError("BILLING_PROVIDER is none or limestation")
        prices: dict[str, int] = {}
        for pair in filter(None, (p.strip() for p in os.getenv("PLAN_PRICES", "").split(","))):
            name, _, cents = pair.partition("=")
            if not cents.strip().isdigit() or int(cents) <= 0:
                raise RuntimeError(f"PLAN_PRICES: {pair!r} isn't plan=cents")
            prices[name.strip()] = int(cents)
        if provider == "limestation":
            for name in ("LIMESTATION_SECRET_KEY", "LIMESTATION_WEBHOOK_SECRET", "LIMESTATION_BRAND", "SITE_URL"):
                _required(name)
        retry = [int(d) for d in (os.getenv("BILLING_RETRY_DAYS") or "1,3,7,14").split(",") if d.strip()]
        return Settings(
            database_url=url,
            database_ssl=DatabaseSsl(mode, root),
            admin_token=admin,
            allowed_origins=origins,
            billing_provider=provider,
            limestation_url=(os.getenv("LIMESTATION_URL") or "https://sandbox-api.limestation.unicrongroup.com").rstrip("/"),
            limestation_secret_key=os.getenv("LIMESTATION_SECRET_KEY") or None,
            limestation_webhook_secret=os.getenv("LIMESTATION_WEBHOOK_SECRET") or None,
            limestation_brand=os.getenv("LIMESTATION_BRAND") or None,
            site_url=(os.getenv("SITE_URL") or "https://addresses.example.nz").rstrip("/"),
            plan_prices=prices,
            billing_grace_days=int(os.getenv("BILLING_GRACE_DAYS") or 30),
            billing_retry_days=retry,
            renewal_interval=int(os.getenv("RENEWAL_INTERVAL") or 300),
        )
