
import os
import time
import json
import hmac
import hashlib
import base64
import secrets
import re

from fastapi import HTTPException


# ============================================================
# CONFIGURATION
# ============================================================

SESSION_LIFETIME_SECONDS = 8 * 60 * 60
PASSWORD_ITERATIONS = 600_000
MIN_PASSWORD_ITERATIONS = 100_000
MAX_PASSWORD_ITERATIONS = 2_000_000

SUPPORTED_ROLES = {"staff", "admin", "clinician"}

MAX_SESSION_TOKEN_LENGTH = 4096
MAX_CUSTOMER_KEY_LENGTH = 256

_B64_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
_HEX_PATTERN = re.compile(r"^[a-f0-9]{64}$")


# ============================================================
# BASE64 HELPERS
# ============================================================

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(value: str) -> bytes:
    if not isinstance(value, str) or not value:
        raise ValueError("Invalid Base64 value")

    if not _B64_PATTERN.fullmatch(value):
        raise ValueError("Invalid Base64 characters")

    padded = value + "=" * (-len(value) % 4)

    return base64.b64decode(
        padded,
        altchars=b"-_",
        validate=True
    )


# ============================================================
# APPLICATION AUTHENTICATION SECRET
# ============================================================

def secret() -> bytes:
    value = os.getenv("QS_AUTH_SECRET", "")

    if not isinstance(value, str) or len(value) < 32:
        raise RuntimeError(
            "QS_AUTH_SECRET must contain at least "
            "32 characters."
        )

    return value.encode("utf-8")


# ============================================================
# CLINICIAN PASSWORD SECURITY
# ============================================================

def hash_clinician_password(password: str) -> str:
    """
    PBKDF2-HMAC-SHA256 password hashing.

    Every password receives a unique random salt.
    """

    if not isinstance(password, str):
        raise ValueError("Password must be a string")

    if not 1 <= len(password) <= 200:
        raise ValueError("Password length must be between 1 and 200")

    salt = secrets.token_bytes(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS
    )

    return (
        f"pbkdf2_sha256${PASSWORD_ITERATIONS}$"
        f"{_b64(salt)}${_b64(password_hash)}"
    )


def verify_clinician_password(
    password: str,
    stored_hash: str
) -> bool:
    """
    Safely verify a stored PBKDF2 password hash.
    """

    try:
        if not isinstance(password, str):
            return False

        if len(password) > 200:
            return False

        if not isinstance(stored_hash, str):
            return False

        if len(stored_hash) > 512:
            return False

        parts = stored_hash.split("$")

        if len(parts) != 4:
            return False

        algorithm, iterations, salt_text, expected_text = parts

        if algorithm != "pbkdf2_sha256":
            return False

        iterations = int(iterations)

        if not MIN_PASSWORD_ITERATIONS <= iterations <= MAX_PASSWORD_ITERATIONS:
            return False

        salt = _unb64(salt_text)
        expected_hash = _unb64(expected_text)

        if len(salt) != 16 or len(expected_hash) != 32:
            return False

        actual_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            iterations
        )

        return hmac.compare_digest(
            actual_hash,
            expected_hash
        )

    except (TypeError, ValueError, OverflowError):
        return False


# ============================================================
# SESSION CREATION
# ============================================================

def make_session(role, clinician_id=None):
    """
    Create a signed authentication session.

    Supported roles:
        staff
        admin
        clinician
    """

    if not isinstance(role, str) or role not in SUPPORTED_ROLES:
        raise ValueError("Unsupported session role")

    if role == "clinician":
        if (
            isinstance(clinician_id, bool)
            or not isinstance(clinician_id, (int, str))
            or not str(clinician_id).strip()
            or str(clinician_id).strip() == "0"
        ):
            raise ValueError("Valid clinician ID is required")

    elif clinician_id is not None:
        raise ValueError(
            "Clinician ID is only permitted for clinician sessions"
        )

    current_time = int(time.time())

    payload = {
        "role": role,
        "iat": current_time,
        "exp": current_time + SESSION_LIFETIME_SECONDS,
        "nonce": secrets.token_hex(16)
    }

    if role == "clinician":
        payload["clinician_id"] = clinician_id

    body = _b64(
        json.dumps(
            payload,
            separators=(",", ":"),
            ensure_ascii=True
        ).encode("utf-8")
    )

    signature = _b64(
        hmac.new(
            secret(),
            body.encode("ascii"),
            hashlib.sha256
        ).digest()
    )

    return body + "." + signature


# ============================================================
# SESSION VERIFICATION
# ============================================================

def verify_session(token, allowed):
    """
    Verify:
    - Token structure
    - HMAC signature
    - Payload structure
    - Expiry
    - Role authorization
    - Clinician identity
    """

    # Surface missing application configuration rather than
    # disguising it as an invalid user session.
    signing_secret = secret()

    try:
        if not isinstance(token, str):
            raise ValueError("Invalid token")

        if not 1 <= len(token) <= MAX_SESSION_TOKEN_LENGTH:
            raise ValueError("Invalid token length")

        if not isinstance(allowed, (list, tuple, set, frozenset)):
            raise ValueError("Invalid allowed roles")

        body, signature = token.split(".", 1)

        if not body or not signature:
            raise ValueError("Invalid token structure")

        supplied_signature = _unb64(signature)

        expected_signature = hmac.new(
            signing_secret,
            body.encode("ascii"),
            hashlib.sha256
        ).digest()

        if not hmac.compare_digest(
            supplied_signature,
            expected_signature
        ):
            raise ValueError("Invalid signature")

        payload = json.loads(_unb64(body).decode("utf-8"))

        if not isinstance(payload, dict):
            raise ValueError("Invalid payload")

        role = payload.get("role")
        expiry = payload.get("exp")
        issued_at = payload.get("iat")
        nonce = payload.get("nonce")

        if role not in SUPPORTED_ROLES:
            raise ValueError("Invalid role")

        if role not in allowed:
            raise ValueError("Unauthorized role")

        if isinstance(expiry, bool) or not isinstance(expiry, int):
            raise ValueError("Invalid expiry")

        if expiry <= int(time.time()):
            raise ValueError("Expired session")

        if issued_at is not None:
            if isinstance(issued_at, bool) or not isinstance(issued_at, int):
                raise ValueError("Invalid issue time")

            if issued_at > int(time.time()) + 60:
                raise ValueError("Invalid issue time")

            if expiry <= issued_at:
                raise ValueError("Invalid session lifetime")

            if expiry - issued_at > SESSION_LIFETIME_SECONDS:
                raise ValueError("Excessive session lifetime")

        if not isinstance(nonce, str) or len(nonce) != 32:
            raise ValueError("Invalid session nonce")

        if role == "clinician":
            clinician_id = payload.get("clinician_id")

            if (
                isinstance(clinician_id, bool)
                or not isinstance(clinician_id, (int, str))
                or not str(clinician_id).strip()
                or str(clinician_id).strip() == "0"
            ):
                raise ValueError("Invalid clinician identity")

        return payload

    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired login token"
        )


# ============================================================
# BEARER TOKEN EXTRACTION
# ============================================================

def _extract_bearer(authorization, error_message):
    if not isinstance(authorization, str):
        raise HTTPException(
            status_code=401,
            detail=error_message
        )

    scheme, separator, token = authorization.partition(" ")

    if (
        not separator
        or scheme.lower() != "bearer"
        or not token
        or token != token.strip()
        or any(character.isspace() for character in token)
        or len(token) > MAX_SESSION_TOKEN_LENGTH
    ):
        raise HTTPException(
            status_code=401,
            detail=error_message
        )

    return token


# ============================================================
# ROLE-BASED AUTHORIZATION
# ============================================================

def require_role(authorization, roles):
    """
    Require a valid Bearer session with an allowed role.
    Returns the authenticated session payload.
    """

    token = _extract_bearer(
        authorization,
        "Login required"
    )

    return verify_session(token, roles)


# ============================================================
# CUSTOMER TOKEN AUTHENTICATION
# ============================================================

def require_customer(token_id, authorization):
    """
    Authenticate a customer using their queue access key.

    The database stores only the SHA-256 hash of the key.
    """

    supplied_key = _extract_bearer(
        authorization,
        "Customer access key required"
    )

    if not 20 <= len(supplied_key) <= MAX_CUSTOMER_KEY_LENGTH:
        raise HTTPException(
            status_code=401,
            detail="Invalid customer access key"
        )

    if not isinstance(token_id, int) or isinstance(token_id, bool):
        raise HTTPException(
            status_code=401,
            detail="Invalid customer access key"
        )

    from db import connect

    with connect() as connection:
        row = connection.execute(
            """
            SELECT access_key_hash
            FROM tokens
            WHERE id = ?
            """,
            (token_id,)
        ).fetchone()

    if not row:
        raise HTTPException(
            status_code=401,
            detail="Invalid customer access key"
        )

    stored_hash = row["access_key_hash"]

    if not isinstance(stored_hash, str):
        raise HTTPException(
            status_code=401,
            detail="Invalid customer access key"
        )

    if not _HEX_PATTERN.fullmatch(stored_hash):
        raise HTTPException(
            status_code=401,
            detail="Invalid customer access key"
        )

    supplied_hash = hashlib.sha256(
        supplied_key.encode("utf-8")
    ).hexdigest()

    if not hmac.compare_digest(
        supplied_hash,
        stored_hash
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid customer access key"
        )

    return None
