
import os
import time
import json
import hmac
import hashlib
import base64
import secrets

from fastapi import HTTPException


# ============================================================
# BASE64 HELPERS
# ============================================================

def _b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(value):
    return base64.urlsafe_b64decode(
        value + "=" * (-len(value) % 4)
    )


# ============================================================
# APPLICATION AUTHENTICATION SECRET
# ============================================================

def secret():
    value = os.getenv("QS_AUTH_SECRET", "")

    if len(value) < 32:
        raise RuntimeError(
            "QS_AUTH_SECRET must be set to a random secret "
            "of at least 32 characters."
        )

    return value.encode()


# ============================================================
# CLINICIAN PASSWORD SECURITY
# ============================================================

def hash_clinician_password(password: str) -> str:
    """
    Hash clinician password using PBKDF2-HMAC-SHA256.
    A unique random salt is generated for every password.
    """

    if not isinstance(password, str) or not password:
        raise ValueError("Password cannot be empty")

    iterations = 600_000
    salt = secrets.token_bytes(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations
    )

    return (
        f"pbkdf2_sha256${iterations}$"
        f"{_b64(salt)}${_b64(password_hash)}"
    )


def verify_clinician_password(
    password: str,
    stored_hash: str
) -> bool:
    """
    Verify clinician password against its stored hash.
    """

    try:
        if not isinstance(password, str):
            return False

        if not isinstance(stored_hash, str):
            return False

        algorithm, iterations, salt, expected_hash = (
            stored_hash.split("$")
        )

        if algorithm != "pbkdf2_sha256":
            return False

        iterations = int(iterations)

        if not 100_000 <= iterations <= 2_000_000:
            return False

        actual_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            _unb64(salt),
            iterations
        )

        return hmac.compare_digest(
            _b64(actual_hash),
            expected_hash
        )

    except (AttributeError, TypeError, ValueError):
        return False


# ============================================================
# SESSION CREATION
# ============================================================

def make_session(role, clinician_id=None):
    """
    Create an authenticated session.

    Supported roles:
        staff
        admin
        clinician

    Clinician sessions include clinician_id.
    """

    payload = {
        "role": role,
        "exp": int(time.time()) + 8 * 3600,
        "nonce": secrets.token_hex(8)
    }

    if role == "clinician":
        if not clinician_id:
            raise ValueError(
                "Clinician ID is required for clinician sessions"
            )

        payload["clinician_id"] = clinician_id

    body = _b64(
        json.dumps(
            payload,
            separators=(",", ":")
        ).encode()
    )

    signature = _b64(
        hmac.new(
            secret(),
            body.encode(),
            hashlib.sha256
        ).digest()
    )

    return body + "." + signature


# ============================================================
# SESSION VERIFICATION
# ============================================================

def verify_session(token, allowed):
    """
    Verify session signature, expiry and role.
    """

    try:
        body, signature = token.split(".", 1)

        expected = _b64(
            hmac.new(
                secret(),
                body.encode(),
                hashlib.sha256
            ).digest()
        )

        if not hmac.compare_digest(
            signature,
            expected
        ):
            raise ValueError()

        payload = json.loads(_unb64(body))

        if payload["exp"] < int(time.time()):
            raise ValueError()

        if payload["role"] not in allowed:
            raise ValueError()

        if payload["role"] == "clinician":
            if not payload.get("clinician_id"):
                raise ValueError()

        return payload

    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired login token"
        )


# ============================================================
# ROLE-BASED AUTHORIZATION
# ============================================================

def require_role(authorization, roles):
    """
    Require a valid Bearer session with an allowed role.
    Returns the authenticated session payload.
    """

    if (
        not authorization
        or not authorization.startswith("Bearer ")
    ):
        raise HTTPException(
            status_code=401,
            detail="Login required"
        )

    token = authorization[7:]

    return verify_session(token, roles)


# ============================================================
# CUSTOMER TOKEN AUTHENTICATION
# ============================================================

def require_customer(token_id, authorization):
    """
    Authenticate customer using their queue access key.

    The database stores only the SHA-256 hash of the key.
    """

    if (
        not authorization
        or not authorization.startswith("Bearer ")
    ):
        raise HTTPException(
            status_code=401,
            detail="Customer access key required"
        )

    supplied_key = authorization[7:]

    from db import connect

    with connect() as c:
        row = c.execute(
            """
            SELECT access_key_hash
            FROM tokens
            WHERE id = ?
            """,
            (token_id,)
        ).fetchone()

    if not row or not row["access_key_hash"]:
        raise HTTPException(
            status_code=401,
            detail="Invalid customer access key"
        )

    supplied_hash = hashlib.sha256(
        supplied_key.encode()
    ).hexdigest()

    if not hmac.compare_digest(
        supplied_hash,
        row["access_key_hash"]
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid customer access key"
        )

    return None
