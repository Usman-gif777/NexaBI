"""OpenID Connect relying party: authorization code flow with PKCE, id_token verification (RS256).

Only what is needed to sign people in: discovery, JWKS, the token exchange and the checks the specification requires
(signature, issuer, audience, expiry, nonce). Provider responses are never echoed to the browser; failures become one
generic message and are logged without tokens.
"""

import base64
import hashlib
import json
import logging
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from app.core import secretbox
from app.core.config import Settings

logger = logging.getLogger(__name__)
LEEWAY = 120
STATE_TTL = 600


class OidcError(Exception):
    """Sign-in with the identity provider failed (the reason is logged, never shown)."""


def http_client() -> httpx.Client:
    """Overridable in tests (a mock identity provider); production talks to the real one with TLS verification on."""
    return httpx.Client(timeout=10, follow_redirects=False)


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


@dataclass
class Claims:
    subject: str
    email: str
    name: str


class OidcClient:
    def __init__(self, settings: Settings) -> None:
        self.s = settings
        self._meta: dict | None = None
        self._jwks: dict | None = None

    # ------------------------------------------------------------------ discovery
    @property
    def redirect_uri(self) -> str:
        return f"{(self.s.public_base_url or '').rstrip('/')}/api/v1/auth/oidc/callback"

    def metadata(self, client: httpx.Client) -> dict:
        if self._meta is None:
            issuer = (self.s.oidc_issuer or "").rstrip("/")
            r = client.get(f"{issuer}/.well-known/openid-configuration")
            r.raise_for_status()
            meta = r.json()
            if meta.get("issuer", "").rstrip("/") != issuer:
                raise OidcError("issuer in discovery document does not match configuration")
            for k in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
                if not str(meta.get(k, "")).startswith(("https://", "http://")):
                    raise OidcError(f"discovery document lacks {k}")
            self._meta = meta
        return self._meta

    def _keys(self, client: httpx.Client, refresh: bool = False) -> list[dict]:
        if self._jwks is None or refresh:
            r = client.get(self.metadata(client)["jwks_uri"])
            r.raise_for_status()
            self._jwks = r.json()
        return list(self._jwks.get("keys", []))

    # ------------------------------------------------------------------ step 1: where to send the browser
    def start(self) -> tuple[str, str]:
        """Returns (authorization URL, sealed state cookie value)."""
        with http_client() as c:
            meta = self.metadata(c)
        state, nonce, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        challenge = _b64e(hashlib.sha256(verifier.encode()).digest())
        query = urlencode({
            "response_type": "code", "client_id": self.s.oidc_client_id, "redirect_uri": self.redirect_uri,
            "scope": self.s.oidc_scopes, "state": state, "nonce": nonce,
            "code_challenge": challenge, "code_challenge_method": "S256",
        })
        sealed = secretbox.encrypt(json.dumps({"s": state, "n": nonce, "v": verifier, "x": int(time.time()) + STATE_TTL}))
        return f"{meta['authorization_endpoint']}?{query}", sealed

    # ------------------------------------------------------------------ step 2: the provider sent the person back
    def finish(self, code: str, state: str, sealed: str | None) -> Claims:
        if not sealed:
            raise OidcError("state cookie missing")
        try:
            saved = json.loads(secretbox.decrypt(sealed))
        except (secretbox.SecretBoxError, ValueError) as exc:
            raise OidcError("state cookie unreadable") from exc
        if saved.get("x", 0) < time.time() or not secrets.compare_digest(str(saved.get("s")), state):
            raise OidcError("state mismatch or expired")
        with http_client() as c:
            meta = self.metadata(c)
            r = c.post(meta["token_endpoint"], data={
                "grant_type": "authorization_code", "code": code, "redirect_uri": self.redirect_uri,
                "client_id": self.s.oidc_client_id, "code_verifier": saved["v"],
                "client_secret": self.s.oidc_client_secret.get_secret_value() if self.s.oidc_client_secret else "",
            })
            if r.status_code != 200:
                raise OidcError(f"token endpoint answered {r.status_code}")
            id_token = r.json().get("id_token")
            if not isinstance(id_token, str):
                raise OidcError("no id_token in token response")
            payload = self._verify(c, id_token)
        return self._claims(payload, saved["n"])

    # ------------------------------------------------------------------ id_token
    def _verify(self, client: httpx.Client, token: str) -> dict:
        try:
            h, p, sig = token.split(".")
            header, payload = json.loads(_b64d(h)), json.loads(_b64d(p))
            signature = _b64d(sig)
        except (ValueError, json.JSONDecodeError) as exc:
            raise OidcError("malformed id_token") from exc
        if header.get("alg") != "RS256":  # never "none", never HMAC with a public key
            raise OidcError("unsupported id_token algorithm")
        key = None
        for refresh in (False, True):  # a rotated key: look once more
            key = next((k for k in self._keys(client, refresh) if k.get("kid") == header.get("kid") and k.get("kty") == "RSA"), None)
            if key:
                break
        if key is None:
            raise OidcError("signing key not found")
        pub = rsa.RSAPublicNumbers(int.from_bytes(_b64d(key["e"]), "big"), int.from_bytes(_b64d(key["n"]), "big")).public_key()
        try:
            pub.verify(signature, f"{h}.{p}".encode(), padding.PKCS1v15(), hashes.SHA256())
        except InvalidSignature as exc:
            raise OidcError("bad id_token signature") from exc
        return payload

    def _claims(self, p: dict, nonce: str) -> Claims:
        now = time.time()
        if str(p.get("iss", "")).rstrip("/") != (self.s.oidc_issuer or "").rstrip("/"):
            raise OidcError("wrong issuer")
        aud = p.get("aud")
        auds = aud if isinstance(aud, list) else [aud]
        if self.s.oidc_client_id not in auds or (len(auds) > 1 and p.get("azp") != self.s.oidc_client_id):
            raise OidcError("wrong audience")
        if not isinstance(p.get("exp"), (int, float)) or p["exp"] < now - LEEWAY:
            raise OidcError("id_token expired")
        if isinstance(p.get("iat"), (int, float)) and p["iat"] > now + LEEWAY * 2:
            raise OidcError("id_token issued in the future")
        if not secrets.compare_digest(str(p.get("nonce", "")), nonce):
            raise OidcError("nonce mismatch")
        sub, email = p.get("sub"), p.get("email")
        if not sub or not isinstance(email, str) or "@" not in email:
            raise OidcError("id_token lacks subject or e-mail")
        if p.get("email_verified") is False or str(p.get("email_verified", "")).lower() == "false":
            raise OidcError("e-mail not verified by the provider")
        email = email.strip().lower()
        allowed = self.s.oidc_allowed_domains
        if allowed and email.rsplit("@", 1)[1] not in allowed:
            raise OidcError("e-mail domain not allowed")
        name = str(p.get("name") or p.get("preferred_username") or email.split("@")[0])[:120].strip() or email
        return Claims(subject=str(sub)[:255], email=email, name=name)
