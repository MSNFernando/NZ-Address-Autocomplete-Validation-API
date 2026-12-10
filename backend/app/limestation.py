"""LimeStation (UG's payment platform): the few calls billing needs, and checking its webhooks' signatures.

Every POST carries an Idempotency-Key, so a request sent again after a timeout is done once. The secret key never
leaves this process and is never logged."""
import hashlib
import hmac
import time

import httpx

from .errors import ApiError

SIGNATURE_TOLERANCE = 300  # seconds: an older (or newer) delivery is refused, so a captured one can't be replayed


class Refused(Exception):
    """LimeStation answered with an error (4xx): not worth sending again as it is."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message


class LimeStation:
    def __init__(self, base_url: str, secret_key: str, transport: httpx.AsyncBaseTransport | None = None):
        self._http = httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=30, transport=transport,
                                       headers={"Authorization": f"Bearer {secret_key}", "Accept": "application/json"})

    async def close(self) -> None:
        await self._http.aclose()

    async def _send(self, method: str, path: str, body: dict | None = None, idempotency_key: str | None = None) -> dict:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        try:
            r = await self._http.request(method, path, json=body, headers=headers)
        except httpx.HTTPError as e:
            raise ApiError(503, "billing_unavailable", "The payment platform isn't answering. Try again in a minute.") from e
        if r.status_code >= 500:
            raise ApiError(503, "billing_unavailable", "The payment platform isn't answering. Try again in a minute.")
        data = r.json() if r.content else {}
        if r.status_code >= 400:
            raise Refused(r.status_code, str(data.get("code") or data.get("error", {}).get("code") or "refused"),
                          str(data.get("detail") or data.get("message") or data.get("error", {}).get("message") or ""))
        return data

    async def create_checkout_session(self, body: dict, idempotency_key: str) -> dict:
        return await self._send("POST", "/v1/checkout-sessions", body, idempotency_key)

    async def checkout_session(self, session_id: str) -> dict:
        return await self._send("GET", f"/v1/checkout-sessions/{session_id}")

    async def create_payment(self, body: dict, idempotency_key: str) -> dict:
        return await self._send("POST", "/v1/payments", body, idempotency_key)

    async def payment(self, payment_id: str) -> dict:
        return await self._send("GET", f"/v1/payments/{payment_id}")

    async def receipt(self, receipt_id: str) -> dict:
        return await self._send("GET", f"/v1/receipts/{receipt_id}")

    async def revoke_consent(self, consent_id: str, idempotency_key: str) -> dict:
        return await self._send("POST", f"/v1/consents/{consent_id}/revoke", {}, idempotency_key)


def signature_ok(raw_body: bytes, header: str | None, secret: str, now: float | None = None) -> bool:
    """LimeStation-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256 of "{t}.{body}"> (two v1 values for a day after the
    secret is rolled: either may match). Refused when t is more than SIGNATURE_TOLERANCE from now."""
    if not header or not secret:
        return False
    parts = [p.split("=", 1) for p in header.split(",") if "=" in p]
    t = next((v for k, v in parts if k.strip() == "t"), None)
    try:
        t_int = int(t)
    except (TypeError, ValueError):
        return False
    if abs((now if now is not None else time.time()) - t_int) > SIGNATURE_TOLERANCE:
        return False
    expected = hmac.new(secret.encode(), f"{t_int}.".encode() + raw_body, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, v.strip()) for k, v in parts if k.strip() == "v1")


def sign(raw_body: bytes, secret: str, t: int | None = None) -> str:
    """The header LimeStation would send (for tests and the stand-in)."""
    t = int(time.time()) if t is None else t
    return f"t={t},v1=" + hmac.new(secret.encode(), f"{t}.".encode() + raw_body, hashlib.sha256).hexdigest()
