"""Firebase Web App configuration loader for ExamBuddy."""

from __future__ import annotations

import os
from typing import Any, Mapping

FIREBASE_KEY_MAP = {
    "apiKey": "FIREBASE_API_KEY",
    "authDomain": "FIREBASE_AUTH_DOMAIN",
    "projectId": "FIREBASE_PROJECT_ID",
    "storageBucket": "FIREBASE_STORAGE_BUCKET",
    "messagingSenderId": "FIREBASE_MESSAGING_SENDER_ID",
    "appId": "FIREBASE_APP_ID",
}

REQUIRED_FIREBASE_FIELDS = ("apiKey", "authDomain", "projectId")


def _read_secret_value(secrets_obj: Mapping[str, Any] | None, camel_key: str, env_key: str) -> str:
    """Safely read a secret from nested [firebase] or top-level keys."""
    if secrets_obj is not None:
        try:
            if "firebase" in secrets_obj:
                fb_section = secrets_obj["firebase"]
                if isinstance(fb_section, Mapping):
                    val = fb_section.get(camel_key) or fb_section.get(env_key)
                    if val:
                        return str(val).strip()
        except Exception:
            pass

        try:
            if env_key in secrets_obj and secrets_obj[env_key]:
                return str(secrets_obj[env_key]).strip()
            if camel_key in secrets_obj and secrets_obj[camel_key]:
                return str(secrets_obj[camel_key]).strip()
        except Exception:
            pass

    return (os.getenv(env_key) or "").strip()


def get_firebase_config(secrets_obj: Mapping[str, Any] | None = None) -> dict[str, str]:
    """Return Firebase Web App configuration dictionary from secrets or env."""
    if secrets_obj is None:
        try:
            import streamlit as st
            secrets_obj = st.secrets
        except Exception:
            secrets_obj = None

    return {
        camel_key: _read_secret_value(secrets_obj, camel_key, env_key)
        for camel_key, env_key in FIREBASE_KEY_MAP.items()
    }


def _is_placeholder(value: str) -> bool:
    lowered = value.strip().lower()
    if not lowered:
        return True
    return (
        lowered.startswith("your_")
        or lowered.startswith("<your")
        or lowered in {"changeme", "placeholder", "none", "null"}
    )


def is_firebase_configured(config: Mapping[str, str] | None = None) -> bool:
    """Return True when required Firebase Web App fields are populated with real values."""
    cfg = config if config is not None else get_firebase_config()
    return all(not _is_placeholder(str(cfg.get(field, ""))) for field in REQUIRED_FIREBASE_FIELDS)
