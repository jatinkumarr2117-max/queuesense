import os
import time
import json
import hmac
import hashlib
import base64
import secrets

from fastapi import HTTPException


def _b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(value):
    return base64.urlsafe_b64decode(
        value + "=" * (-len(value) % 4)
    )


def secret():
    value = os.getenv("QS_AUTH_SECRET", "")

    if len(value) < 32:
        raise RuntimeError(
            "QS_AUTH_SECRET must be set to a random secret "
            "of at least 32 characters."
        )

    return value.encode()


def make_session(role):
    payload = {
        "role": role,
        "exp": int(time.time()) + 8 * 3600,
        "nonce": secrets.token_hex(8)
    }

    body = _b64(
        json.dumps(payload, separators=(",", ":")).encode()
    )

    signature = _b64(
        hmac.new(
            secret(),
            body.encode(),
            hashlib.sha256
        ).digest()
    )

    return body + "." + signature


def verify_session(token, allowed):
    try:
        body, signature = token.split(".", 1)

        expected = _b64(
            hmac.new(
                secret(),
                body.encode(),
                hashlib.sha256
            ).digest()
        )

        if not hmac.compare_digest(signature, expected):
            raise ValueError()

        payload = json.loads(_unb64(body))

        if payload["exp"] < int(time.time()):
            raise ValueError()

        if payload["role"] not in allowed:
            raise ValueError()

        return payload

    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired login token"
        )


def require_role(authorization, roles):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Login required"
        )

    token = authorization[7:]

    return verify_session(token, roles)


def require_customer(token_id, authorization):
    if not authorization or not authorization.startswith("Bearer "):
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
            WHERE id=?
            """,
            (token_id,)
        ).fetchone()

    if not row or not row["access_key_hash"]:
        raise HTTPException(
            status_code=401,
            detail=(
                "This is an older token without a secure access key. "
                "Please join again."
            )
        )

    digest = hashlib.sha256(
        supplied_key.encode()
    ).hexdigest()

    if not hmac.compare_digest(
        digest,
        row["access_key_hash"]
    ):
        raise HTTPException(
            status_code=403,
            detail="Incorrect customer access key"
        )