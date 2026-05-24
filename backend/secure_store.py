from __future__ import annotations

import base64
import hashlib
import json
import os
from typing import Any

from cryptography.fernet import Fernet, InvalidToken


def _build_fernet() -> Fernet:
    secret = os.environ.get("DATA_ENCRYPTION_KEY") or os.environ.get("JWT_SECRET")
    if not secret:
        raise RuntimeError("DATA_ENCRYPTION_KEY or JWT_SECRET is required for encrypted settings storage")
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_text(value: str) -> str:
    return _build_fernet().encrypt((value or "").encode("utf-8")).decode("utf-8")


def decrypt_text(value: str | None) -> str:
    if not value:
        return ""
    try:
        return _build_fernet().decrypt(value.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise RuntimeError("Encrypted value could not be decrypted with the current key") from exc


def encrypt_json(value: Any) -> str:
    return encrypt_text(json.dumps(value, separators=(",", ":"), ensure_ascii=False))


def decrypt_json(value: str | None) -> Any:
    raw = decrypt_text(value)
    if not raw:
        return None
    return json.loads(raw)
