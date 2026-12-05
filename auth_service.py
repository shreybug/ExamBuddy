"""Authentication models, error mapping, and guest workspace helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional

DEFAULT_SUBJECT = "General Engineering"
GUEST_DISPLAY_NAME = "Guest Mode"

AUTH_ERROR_MESSAGES = {
    "auth/popup-closed-by-user": "Sign-in was cancelled because the Google popup was closed. Please try again.",
    "auth/cancelled-popup-request": "A previous sign-in popup was cancelled. Please click Continue with Google once.",
    "auth/popup-blocked": "Your browser blocked the Google sign-in popup. Allow popups for this site and try again.",
    "auth/network-request-failed": "Network error while contacting Google. Check your internet connection or continue as Guest.",
    "auth/unauthorized-domain": "This domain is not authorized for Google OAuth in Firebase Console (Authentication -> Settings -> Authorized domains).",
    "auth/operation-not-allowed": "Google Sign-In is not enabled in your Firebase project. Enable the Google provider in Firebase Authentication.",
    "auth/invalid-api-key": "Invalid Firebase API key. Verify your Firebase configuration in .env or .streamlit/secrets.toml.",
    "auth/user-disabled": "This Google account has been disabled in Firebase Authentication.",
    "auth/account-exists-with-different-credential": "An account already exists with this email using a different sign-in method.",
    "network-timeout": "Authentication timed out. Check your connection or continue in Guest Mode.",
    "missing-config": "Google Sign-In is not configured yet. Add Firebase Web App credentials in .env or .streamlit/secrets.toml, or use Guest Mode.",
}


@dataclass(frozen=True)
class UserSession:
    """Represents the active authenticated Google user or Guest Mode session."""

    uid: Optional[str]
    email: Optional[str]
    display_name: str
    photo_url: Optional[str]
    id_token: Optional[str]
    is_guest: bool
    provider: str

    @property
    def initials(self) -> str:
        """Return 1-2 uppercase initials for avatar fallback when photo_url is missing."""
        if self.is_guest:
            return "G"
        source = (self.display_name or self.email or "U").strip()
        parts = [p for p in source.replace("@", " ").split() if p]
        if len(parts) >= 2:
            return (parts[0][0] + parts[1][0]).upper()
        return source[:2].upper() if len(source) >= 2 else source[0].upper()

    @property
    def storage_label(self) -> str:
        """Human-readable label for current session type."""
        return "Temporary local session" if self.is_guest else (self.email or "Cloud Synced")

    def to_public_dict(self) -> dict[str, Any]:
        """Serialize non-sensitive user fields for UI components."""
        return {
            "uid": self.uid,
            "email": self.email,
            "displayName": self.display_name,
            "photoURL": self.photo_url,
            "isGuest": self.is_guest,
            "provider": self.provider,
            "initials": self.initials,
        }


def create_guest_session() -> UserSession:
    """Initialize an isolated anonymous/local guest session without cloud credentials."""
    return UserSession(
        uid=None,
        email=None,
        display_name=GUEST_DISPLAY_NAME,
        photo_url=None,
        id_token=None,
        is_guest=True,
        provider="guest",
    )


def user_from_auth_payload(payload: Mapping[str, Any] | None) -> Optional[UserSession]:
    """Construct a UserSession from JS auth bridge payload; returns None if invalid."""
    if not payload or not payload.get("isAuthenticated"):
        return None

    if payload.get("isGuest"):
        return create_guest_session()

    uid = str(payload.get("uid") or "").strip()
    if not uid:
        return None

    raw_email = payload.get("email")
    email = str(raw_email).strip() if raw_email else None

    raw_name = payload.get("displayName")
    display_name = str(raw_name).strip() if raw_name else ""
    if not display_name:
        display_name = email.split("@")[0] if email and "@" in email else "Google Student"

    raw_photo = payload.get("photoURL")
    photo_url = str(raw_photo).strip() if raw_photo else None
    if photo_url == "":
        photo_url = None

    raw_token = payload.get("idToken")
    id_token = str(raw_token).strip() if raw_token else None

    return UserSession(
        uid=uid,
        email=email,
        display_name=display_name,
        photo_url=photo_url,
        id_token=id_token,
        is_guest=False,
        provider="google.com",
    )


def format_auth_error(code: str | None, fallback_message: str | None = None) -> str:
    """Return a clear user-facing error message for a Firebase/auth error code."""
    normalized = (code or "").strip()
    if normalized in AUTH_ERROR_MESSAGES:
        return AUTH_ERROR_MESSAGES[normalized]
    if fallback_message and fallback_message.strip():
        return f"Sign-in failed: {fallback_message.strip()}"
    return "Authentication could not be completed. Please try again or continue as Guest."


def normalize_checklist(raw: Any) -> dict[str, bool]:
    """Normalize revision checklist state to a clean {key: bool} mapping."""
    defaults = {"chk1": False, "chk2": False, "chk3": False, "chk4": False}
    if not isinstance(raw, Mapping):
        return defaults
    return {k: bool(raw.get(k, False)) for k in defaults}


def empty_subject_record(name: str = DEFAULT_SUBJECT) -> dict[str, Any]:
    """Create a clean in-memory subject data dictionary."""
    return {
        "name": name,
        "chat_history": [],
        "checklist": normalize_checklist(None),
        "exam_progress": {},
        "scores": [],
        "saved_flashcards": [],
        "bookmarks": [],
        "syllabus_refs": [],
        "paper_refs": [],
    }


def serialize_workspace_for_guest(
    subjects: Mapping[str, Mapping[str, Any]],
    current_subject: str,
) -> dict[str, Any]:
    """Serialize subject chats, checklists, and settings for guest localStorage."""
    serialized_subjects: dict[str, Any] = {}
    for subj_name, data in subjects.items():
        history = data.get("chat_history") or []
        clean_history = [
            {"role": str(m.get("role", "user")), "text": str(m.get("text", ""))}
            for m in history
            if isinstance(m, Mapping)
        ]
        serialized_subjects[subj_name] = {
            "name": subj_name,
            "chatHistory": clean_history,
            "checklist": normalize_checklist(data.get("checklist")),
            "examProgress": data.get("exam_progress") or {},
            "scores": data.get("scores") or [],
            "savedFlashcards": data.get("saved_flashcards") or [],
            "bookmarks": data.get("bookmarks") or [],
        }

    return {
        "currentSubject": current_subject or DEFAULT_SUBJECT,
        "subjects": serialized_subjects,
    }


def deserialize_guest_workspace(raw: Any) -> tuple[dict[str, dict[str, Any]], str]:
    """Hydrate Streamlit session subject state from guest localStorage payload."""
    if not isinstance(raw, Mapping):
        return {DEFAULT_SUBJECT: empty_subject_record(DEFAULT_SUBJECT)}, DEFAULT_SUBJECT

    raw_subjects = raw.get("subjects")
    subjects: dict[str, dict[str, Any]] = {}

    if isinstance(raw_subjects, Mapping):
        for subj_name, subj_val in raw_subjects.items():
            clean_name = str(subj_name).strip()
            if not clean_name or not isinstance(subj_val, Mapping):
                continue
            record = empty_subject_record(clean_name)
            raw_hist = subj_val.get("chatHistory") or subj_val.get("chat_history") or []
            if isinstance(raw_hist, list):
                record["chat_history"] = [
                    {"role": str(m.get("role", "user")), "text": str(m.get("text", ""))}
                    for m in raw_hist
                    if isinstance(m, Mapping) and m.get("text") is not None
                ]
            record["checklist"] = normalize_checklist(subj_val.get("checklist"))
            if isinstance(subj_val.get("examProgress"), Mapping):
                record["exam_progress"] = dict(subj_val["examProgress"])
            if isinstance(subj_val.get("scores"), list):
                record["scores"] = list(subj_val["scores"])
            if isinstance(subj_val.get("savedFlashcards"), list):
                record["saved_flashcards"] = list(subj_val["savedFlashcards"])
            if isinstance(subj_val.get("bookmarks"), list):
                record["bookmarks"] = list(subj_val["bookmarks"])
            subjects[clean_name] = record

    if not subjects:
        subjects[DEFAULT_SUBJECT] = empty_subject_record(DEFAULT_SUBJECT)

    requested_subject = str(raw.get("currentSubject") or "").strip()
    current_subject = requested_subject if requested_subject in subjects else next(iter(subjects))
    return subjects, current_subject


def has_meaningful_guest_data(raw: Any) -> bool:
    """Return True if guest workspace contains any user progress worth migrating."""
    if not isinstance(raw, Mapping):
        return False
    raw_subjects = raw.get("subjects")
    if not isinstance(raw_subjects, Mapping):
        return False

    for subj_name, subj_val in raw_subjects.items():
        if str(subj_name).strip() != DEFAULT_SUBJECT:
            return True
        if not isinstance(subj_val, Mapping):
            continue
        hist = subj_val.get("chatHistory") or subj_val.get("chat_history") or []
        if isinstance(hist, list) and len(hist) > 0:
            return True
        checklist = normalize_checklist(subj_val.get("checklist"))
        if any(checklist.values()):
            return True
        if subj_val.get("scores") or subj_val.get("savedFlashcards") or subj_val.get("bookmarks"):
            return True
    return False
