from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from backend.config.settings import get_settings


class JWTConfigurationError(ValueError):
    pass


_password_hasher = PasswordHasher()
_dummy_password_hash = _password_hasher.hash(
    "EstateIQ-invalid-login-placeholder"
)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return _password_hasher.verify(hashed_password, password)
    except (InvalidHashError, VerificationError):
        return False


def verify_unknown_user_password(password: str) -> None:
    verify_password(password, _dummy_password_hash)


def _jwt_settings() -> tuple[str, str, int]:
    settings = get_settings()
    try:
        settings.require_jwt_configuration()
    except ValueError as error:
        raise JWTConfigurationError(
            "JWT authentication configuration is invalid."
        ) from error

    secret = settings.jwt_secret_key
    if secret is None:
        raise JWTConfigurationError(
            "JWT authentication configuration is invalid."
        )
    return (
        secret.get_secret_value(),
        settings.jwt_algorithm,
        settings.access_token_expire_minutes,
    )


def create_access_token(user_id: UUID | str) -> tuple[str, int]:
    secret, algorithm, expires_minutes = _jwt_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=expires_minutes)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "type": "access",
            "iat": now,
            "exp": expires_at,
        },
        secret,
        algorithm=algorithm,
    )
    return token, expires_minutes * 60


def decode_access_token(token: str) -> UUID:
    secret, algorithm, _ = _jwt_settings()
    payload = jwt.decode(
        token,
        secret,
        algorithms=[algorithm],
        options={"require": ["sub", "exp", "iat", "type"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Unsupported token type.")
    return UUID(payload["sub"])
